"""LEAD-REFRESH-01 离线回归用例，基于 dev/customer-management@d675a0d。

放入项目 tests 目录后在项目虚拟环境运行
    python -m pytest -q tests/test_lead_refresh_edge_cases.py

只使用合成记录、假回执与固定时钟，不启动桌面、连接数据库或发送请求。
断言描述修复后应满足的行为。当前版本预计有 3 个失败用例。
"""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "src")]

from dev_refresh_review import anchor, ROUTES
from dev_refresh_sources import Batch, sonla
from verdantrock_leads.cleaning import normalize_match_text, normalize_name
from verdantrock_leads.lead_collection.cn_identity import identity
from verdantrock_leads.lead_collection.contracts import stable_id
from verdantrock_leads.worker.contracts import WorkerError


NOW = datetime(2027, 1, 15, 1, tzinfo=timezone.utc)
DAY = timedelta(days=1)


def company(cc, different=False):
    row = dict(country_code=cc.upper(), address_type="Office", company_type="Concrete",
               address="Other Road" if different else "Fixture Road",
               phone="20000002" if different else "10000001", segments=["mix"])
    if cc == "cn":
        name = "测试甲混凝土有限公司"
        return dict(row, name=name, enterprise_id=identity(name, ""), uscc="",
                    channels=["zj_xls"], sources=[ROUTES["cn"]["zj_xls"]])
    name = "Fixture Concrete Bhd" if different else "Fixture Concrete Sdn Bhd"
    key = normalize_name(normalize_match_text(name))
    proof = dict(pps="1002" if different else "1001", source=ROUTES["my"]["book"] + "#page=5")
    return dict(row, name=name, enterprise_id=stable_id("MY", "company", key),
                cidb=dict(evidence=[proof]))


def make_batch(cc, expired):
    old = company(cc)
    eid = old["enterprise_id"]
    expires = (NOW - DAY if expired else NOW + DAY).isoformat()
    raw = json.dumps(old, sort_keys=True).encode()
    encrypted = b"fixture-only"
    digest = sha256(encrypted if cc == "my" else raw).hexdigest()
    ref = dict(grant="test", until=expires, file="prior", sha256=digest)

    def read_prior(*args):
        if expired:
            raise AssertionError("不得读取已过期原值")
        return raw

    b = Batch.__new__(Batch)
    b.cc = cc
    b.now = lambda: NOW
    b.p = SimpleNamespace(endpoint=ROUTES[cc].__getitem__, load_blob=read_prior,
                          path=lambda _: SimpleNamespace(read_bytes=lambda: encrypted))
    b.scope = dict(revision="test", retention_days=30)
    b.sub = dict(end=(NOW + 60 * DAY).isoformat(),
                 targets={eid: dict(anchor=anchor(old), until=expires)})
    b.grant = dict(revision="fixture")
    b.run = "test"
    b.stored = {eid: {"cidb_ref": ref} if cc == "my" else ref}
    key = "book" if cc == "my" else "zj_xls"
    b.receipts = {key: dict(status=200, received=NOW, ticket=1, version="new",
                            digest=sha256(b"another publication").hexdigest())}
    return b, eid


class IdentityRefreshTests(unittest.TestCase):
    def verify_conflict(self, cc, expired):
        b, eid = make_batch(cc, expired)
        other = company(cc, different=True)
        self.assertEqual(other["enterprise_id"], eid, "本例必须命中相同的名称派生键")
        # 新文件与原文件不同，缺少可独立确认同一主体的证据。
        prepared = b.material(cc, eid, other)
        self.assertIsNone(prepared, "仅凭名称派生键不应生成可写回的观察")

    def test_cn_expired_conflict(self):
        self.verify_conflict("cn", True)

    def test_my_expired_conflict(self):
        self.verify_conflict("my", True)

    def test_active_conflicts_are_rejected(self):
        for cc in ("cn", "my"):
            with self.subTest(cc=cc):
                self.verify_conflict(cc, False)

    def test_matching_active_records_still_renew(self):
        for cc in ("cn", "my"):
            with self.subTest(cc=cc):
                b, eid = make_batch(cc, False)
                self.assertIsNotNone(b.material(cc, eid, company(cc)))


def outage_batch(broken):
    b = Batch.__new__(Batch)
    b.cc = "vn"
    b.p = SimpleNamespace()
    b.receipts = {}
    b.attempts = []
    b.errors = []
    b.seen = set()
    b.unavailable = set()
    b.challenges = set()
    b.halt = False

    def fetch(key):
        b.attempts.append(key)
        group = "enterprises" if key.startswith("phone_") else next(
            g for g in ("registration", "enterprises", "conformity") if g in key
        )
        if group in broken:
            b.receipts[key] = dict(status=500)
            raise WorkerError("api_http_error")
        raw = b"fixture"
        b.receipts[key] = dict(status=200, digest=sha256(raw).hexdigest(), received=NOW)
        return raw

    b.fetch = fetch
    return b


class SonLaRefreshTests(unittest.TestCase):
    def test_phone_queries_obey_enterprises_stop(self):
        b = outage_batch({"enterprises"})
        b.read("search_enterprises_concrete_1", len)
        for tax in ("1111111101", "1111111102", "1111111103"):
            b.read("phone_" + tax, len)
        # 企业公开信息暂停后，其他数据集仍可完成。
        self.assertEqual(b.read("registration_143", len), 7)
        self.assertEqual(b.attempts, ["search_enterprises_concrete_1", "registration_143"])

    def test_healthy_phone_lookup_still_works(self):
        b = outage_batch(set())
        self.assertEqual(b.read("phone_1111111101", len), 7)
        self.assertEqual(len(b.attempts), 1)

    def test_all_three_down_only_one_probe_each(self):
        b = outage_batch({"conformity", "registration", "enterprises"})
        self.assertEqual(sonla(b), [])
        self.assertEqual(b.attempts, ["conformity_1", "search_registration_concrete_1",
                                      "search_enterprises_concrete_1"])


if __name__ == "__main__":
    unittest.main()

