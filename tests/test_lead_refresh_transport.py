"""绿磐科技 LEAD-REFRESH 离线回归，存入项目 tests 目录。

在项目虚拟环境运行 python -m pytest -q tests/test_lead_refresh_transport.py
覆盖共享请求函数与原账本的跨日防重。网络、权限与回执存储用替身，
仅使用临时 SQLite 和测试时钟。旧版 85a283e 预计在两个 SSL 用例失败。
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4
import sys
import tempfile

import requests
from urllib3.exceptions import ProtocolError, SSLError

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "src")]

import dev_cidb
from dev_lead_refresh import result
from verdantrock_leads.multi_source.usage import UsageLedger
from verdantrock_leads.worker.contracts import WorkerError


def interrupted_body(error, first_chunk):
    """经由 requests 的真实流式迭代器将底层异常转换成请求异常。"""
    def stream(*args, **kwargs):
        if first_chunk:
            yield b"%PDF-1.7 fixture first chunk"
        raise error

    response = requests.Response()
    response.status_code = 200
    response.raw = Mock(stream=stream)
    return response


class ReceiptSafetyTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.now = datetime(2027, 1, 5, 1, tzinfo=timezone.utc)
        path = Path(folder.name) / "fixture.sqlite3"
        self.ledger = UsageLedger(path)
        self.provider = dev_cidb.Certification.__new__(dev_cidb.Certification)
        self.provider.worker = SimpleNamespace(
            path=path, store=self.ledger, clock=lambda: self.now, _emergency_gate=Mock()
        )
        self.provider.check = Mock()
        self.provider.endpoint = Mock(return_value="https://fixture.invalid/book")
        self.provider.audit = Mock()
        self.session = Mock()
        self.maintenance = Mock()

        def make_ledger(*args, **kwargs):
            kwargs["clock"] = lambda: self.now
            return UsageLedger(*args, **kwargs)

        for target, name, replacement in (
            (dev_cidb, "UsageLedger", make_ledger),
            (requests, "Session", Mock(return_value=self.session)),
        ):
            handle = patch.object(target, name, replacement)
            handle.start()
            self.addCleanup(handle.stop)

    def fetch_error(self):
        fetch, _ = self.provider.fetcher(
            {"daily": 2, "interval": 3}, SimpleNamespace(employee_id="fixture"),
            str(uuid4()), Mock(), maintenance=self.maintenance
        )
        with self.assertRaises(WorkerError) as caught:
            fetch("book")
        return caught.exception.code

    def states(self):
        db = self.ledger.connect()
        try:
            return db.execute("SELECT id, status FROM provider_usage ORDER BY id").fetchall()
        finally:
            db.close()

    def check_interruption(self, error, first_chunk=True):
        self.session.get.side_effect = lambda *a, **kw: interrupted_body(error, first_chunk)
        code = self.fetch_error()
        first = self.states()
        decision = result({"fixture"}, {}, [code], 1, self.now)
        self.now += timedelta(days=1)
        # 故意在临时库模拟次日另一入口，必须在请求发出前拦住。
        self.fetch_error()
        with self.subTest(check="schedule"):
            self.assertFalse(decision["retry"], code)
        with self.subTest(check="ledger"):
            self.assertEqual(len(first), 1)
            self.assertIn(first[0][1], {"reserved", "UNKNOWN"})
            self.assertEqual(self.states(), first)
        with self.subTest(check="no_duplicate"):
            self.assertEqual(self.session.get.call_count, 1)
        self.maintenance.received.assert_not_called()

    def test_ssl_failure_after_first_chunk(self):
        self.check_interruption(SSLError("fixture SSL stream interrupted"))

    def test_ssl_failure_after_headers_before_body(self):
        self.check_interruption(SSLError("fixture SSL before body"), first_chunk=False)

    def test_broken_stream_after_first_chunk(self):
        self.check_interruption(ProtocolError("fixture connection interrupted"))

    def test_complete_http_500_has_a_receipt(self):
        reply = requests.Response()
        reply.status_code = 500
        reply._content = b""
        reply._content_consumed = True
        self.session.get.return_value = reply
        self.assertEqual(self.fetch_error(), "api_http_error")
        self.assertEqual([s for _, s in self.states()], ["http_error"])
        self.maintenance.received.assert_called_once()
        self.assertEqual(self.maintenance.received.call_args.args[2], 500)
        self.assertEqual(self.session.get.call_count, 1)


if __name__ == "__main__":
    import unittest
    unittest.main()
