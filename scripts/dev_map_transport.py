"""Foreground map requests only. Source receipts do not acquire the CRM/management writer."""
from datetime import datetime,timezone
from pathlib import Path
from queue import LifoQueue,Empty
from threading import BoundedSemaphore,Lock
from uuid import UUID
import json
import os
import time

import requests
from urllib3.exceptions import NewConnectionError

import d4_workspaces as ws
from dev_global_basemap import inflate
from verdantrock_leads.multi_source.config import Limits
from verdantrock_leads.multi_source.usage import UsageLedger
from verdantrock_leads.response_diagnostics import ResponseFingerprint,ResponseRejection
from verdantrock_leads.worker.contracts import WorkerError

_lock=Lock()
_receipts=Lock()


def record(home,fields):
    # Contents never include URLs, input text, coordinates, route geometry or user labels.
    raw=(json.dumps(fields,separators=(',',':'))+'\n').encode()
    path=ws.safe_path(Path(home)/('map-receipts-'+datetime.now(timezone.utc).strftime('%Y-%m')+'.jsonl'))
    with _receipts:
        if path.exists() and (path.is_symlink() or path.stat().st_nlink!=1):raise WorkerError('unsafe_path')
        with path.open('ab') as target:
            target.write(raw)
            target.flush()
            os.fsync(target.fileno())


class MapTransport:
    def __init__(self,directory):
        self.directory=directory
        self.pool=LifoQueue()
        self.active=set()
        self.limit=BoundedSemaphore(3)

    def fetch(self,scope,key,source,channel,request,parse,*,valid=lambda:True):
        if str(UUID(key))!=key:raise ValueError('operation')
        if not self.limit.acquire(timeout=3):raise WorkerError('map_busy')
        try:return self._run(scope,key,source,channel,request,parse,valid)
        finally:self.limit.release()

    def _run(self,scope,key,source,channel,request,parse,valid):
        from dev_map_online_review import permitted
        def guard(db,provider,run,operation,cost):
            if (provider,run,operation,cost)!=(source,key,channel,0):raise WorkerError('authorization_scope')
            self.directory.worker._emergency_gate(db,provider)
            pending=db.execute("SELECT run_id FROM provider_usage WHERE provider=? AND status IN ('reserved','UNKNOWN')",(provider,))
            if any(row[0] not in self.active for row in pending):raise WorkerError('unsafe_resume')
        ledger=UsageLedger(self.directory.worker.path,initialize=False,reservation_guard=guard)
        if not permitted(scope,source,channel,request):raise WorkerError('authorization_scope')
        cap=scope['services'][source].get('bytes',scope['bytes'])
        tile=source=='openfreemap'
        with _lock:
            if not valid() or key in self.active:raise WorkerError('view_closed')
            if tile:ticket=ledger.reserve_map_view(key,channel)
            else:
                policy=scope['services'][source]
                limits=Limits(max_requests_per_run=1,max_requests_per_day=policy['daily'],
                              min_interval_seconds=policy['interval'],monthly_budget_usd=0)
                ticket=ledger.reserve(source,key,channel,'public',0,limits)
            self.active.add(key)
        try:
            return self._receive(scope,key,source,channel,request,parse,valid,cap,tile,ledger,ticket)
        finally:
            with _lock:self.active.discard(key)

    def _receive(self,scope,key,source,channel,request,parse,valid,cap,tile,ledger,ticket):
        time.sleep(ledger.wait_seconds(ticket))
        try:
            if not valid() or self.directory.authorize()[0]!=scope:raise WorkerError('authorization_scope')
            with self.directory.worker.store.connect() as db:self.directory.worker._emergency_gate(db,source)
        except Exception:
            ledger.finish(ticket,'network_error')
            raise
        status=None;data=bytearray();state='complete';ctype=''
        try:client=self.pool.get_nowait()
        except Empty:
            client=requests.Session()
            client.trust_env=False
            client.headers.update({'User-Agent':'VerdantRock-Desktop/1.0 (interactive map viewer)',
                                   'Accept-Encoding':'gzip','X-Client-Id':'VerdantRock-Desktop'})
        start=time.monotonic()
        try:
            with client.get(request,stream=True,allow_redirects=False,timeout=(3.5,4 if tile else 12)) as response:
                status=response.status_code
                ctype=response.headers.get('Content-Type','')
                if int(response.headers.get('Content-Length') or 0)>cap:
                    state='too_large'
                else:
                    # read1 returns promptly when bytes arrive. A slow trickle
                    # cannot hold every other tile behind a whole-response lock.
                    while True:
                        block=response.raw.read1(65536,decode_content=False)
                        if not block:break
                        data.extend(block)
                        if len(data)>cap:state='too_large';break
                        if time.monotonic()-start>(11 if tile else 300 if source=='geonames_cities' else 18):state='incomplete';break
        except (requests.exceptions.SSLError,requests.ConnectTimeout,requests.exceptions.ReadTimeout):
            ledger.finish(ticket,'network_error')
            raise WorkerError('map_connection') from None
        except requests.ConnectionError as error:
            # A missing network or a refused TCP connection sent no HTTP request.
            # Do not block the next foreground view behind an unsent reservation.
            failure=error.args[0] if error.args else None
            if isinstance(getattr(failure,'reason',failure),NewConnectionError):
                ledger.finish(ticket,'network_error')
                raise WorkerError('map_connection') from None
            if status is None:raise WorkerError('unsafe_resume') from None
            state='incomplete'
        except Exception:
            if status is None:
                # Unknown outcomes stay reserved; never replay with a different key.
                raise WorkerError('unsafe_resume') from None
            state='incomplete'
        finally:
            client.cookies.clear()
            self.pool.put(client)
        fp=ResponseFingerprint.from_body(execution_id=key,usage_id=ticket,format='pbf' if channel=='view' else 'binary' if channel=='download' else 'json',
            parser_version='map.view.v2',http_status=status,content_type=ctype,body=bytes(data),body_state=state)
        audit=dict(grant=scope['revision'],source=source,channel=channel,elapsed_ms=round((time.monotonic()-start)*1000))
        record(self.directory.owner.directory,dict(audit,**fp.model_dump(mode='json')))
        if status not in (200,204) or state!='complete':
            ledger.finish(ticket,'http_error' if status not in (200,204) else
                          'response_limit' if state=='too_large' else 'network_error')
            raise WorkerError('map_version' if status in (404,410) else 'map_unavailable')
        try:
            value=parse(inflate(bytes(data),cap))
        except Exception:
            record(self.directory.owner.directory,dict(audit,usage=ticket,
                rejection=ResponseRejection(stage='content',code='response_format').model_dump(mode='json')))
            ledger.finish(ticket,'format_error')
            raise WorkerError('map_format') from None
        ledger.finish(ticket,'ok')
        if not valid() or self.directory.authorize()[0]!=scope:raise WorkerError('authorization_scope')
        return value
