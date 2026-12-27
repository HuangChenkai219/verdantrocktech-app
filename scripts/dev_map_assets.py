"""Attended map pack installation. No company input, arbitrary URLs or tile services."""
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import sys
import time
from urllib.parse import urljoin, urlsplit
from uuid import uuid4

import requests

import dev_map_review as policy
import d4_workspaces as workspaces
from dev_myhijau import Directory
from verdantrock_leads.multi_source.config import Limits
from verdantrock_leads.multi_source.usage import UsageLedger
from verdantrock_leads.response_diagnostics import ResponseFingerprint, ResponseRejection
from verdantrock_leads.worker.contracts import WorkerError

PACKS={'guangdong':330_000_000,'vietnam':520_000_000,'malaysia':450_000_000}


def allowance(key,used,prior):
    if key not in policy.URLS or used>=2_000_000_000 or {'reserved','UNKNOWN'} & set(prior):
        raise WorkerError('unsafe_resume')
    return min(2_000_000_000-used,PACKS.get(key,145_000_000))


def asset_path(directory,scope,key):
    if key not in policy.URLS:
        raise WorkerError('authorization_scope')
    ext=Path(policy.URLS[key]).suffix
    return workspaces.safe_path(directory/'geography'/scope['revision']/(key+ext))


class MapAssets(Directory):
    policy_reader=staticmethod(policy.current)
    source=policy.SOURCE
    path_for=staticmethod(asset_path)
    allowance=staticmethod(allowance)
    permitted_url=staticmethod(policy.permitted_url)
    single_download=False

    def check(self,scope):
        if self.authorize()[0]!=scope:
            raise WorkerError('authorization_scope')
        with self.worker.store.connect() as db:
            self.worker._emergency_gate(db,self.source)

    def verify_local(self,key):
        scope,actor=self.authorize()
        path=self.path_for(self.owner.directory,scope,key)
        with self.management.connect() as db:
            receipts=db.execute("""SELECT json_extract(value,'$.body_sha256') FROM objects
                WHERE kind=? AND owner=? AND json_extract(value,'$.grant')=?
                AND json_extract(value,'$.channel')=? AND json_extract(value,'$.http_status')=200
                AND json_extract(value,'$.body_state')='complete'""",
                (self.source+'_receive',actor.employee_id,scope['revision'],key)).fetchall()
        with path.open('rb') as f:
            digest=hashlib.file_digest(f,'sha256').hexdigest()
        if not any(r[0]==digest for r in receipts):
            raise WorkerError('source_version_changed')
        return path,digest

    def load(self,key):
        with workspaces.file_lock(self.owner.directory/'dev-standing-review.lock'):
            scope,actor=self.authorize()
            self.check(scope)
            path=self.path_for(self.owner.directory,scope,key)
            if path.is_file():
                self.verify_local(key)
                return 'cached'
            path.parent.mkdir(parents=True,exist_ok=True)
            limits=Limits(max_requests_per_day=scope['daily'],max_requests_per_run=30,
                          min_interval_seconds=scope['interval'],monthly_budget_usd=0)
            def guard(db,provider,run,operation,cost):
                self.worker._emergency_gate(db,self.source)
                if self.single_download and db.execute('SELECT 1 FROM provider_usage WHERE provider=? AND operation=?',
                                                      (provider,operation)).fetchone():
                    raise WorkerError('unsafe_resume')
                if db.execute("SELECT 1 FROM provider_usage WHERE provider=? AND operation=? AND status IN ('reserved','UNKNOWN')",(self.source,key)).fetchone():
                    raise WorkerError('unsafe_resume')
            ledger=UsageLedger(self.worker.path,initialize=False,reservation_guard=guard)
            url=scope['products'][key]
            run=str(uuid4())
            with requests.Session() as session:
                session.trust_env=False
                session.headers.update({'User-Agent':'VerdantRock-LocalMap/1.0 (internal offline extracts)','Accept-Encoding':'identity'})
                for _ in range(3):
                    if not self.permitted_url(key,url):
                        raise WorkerError('authorization_scope')
                    with self.management.connect() as db:
                        used=db.execute("""SELECT coalesce(sum(json_extract(value,'$.body_bytes')),0)
                            FROM objects WHERE kind=? AND owner=? AND json_extract(value,'$.grant')=?""",
                            (self.source+'_receive',actor.employee_id,scope['revision'])).fetchone()[0]
                    with self.worker.store.connect() as db:
                        prior=[r[0] for r in db.execute("SELECT status FROM provider_usage WHERE provider=? AND operation=?",(self.source,key))]
                        if any(r[0] in ('reserved','UNKNOWN') for r in db.execute(
                                'SELECT status FROM provider_usage WHERE provider=?',(self.source,))):
                            raise WorkerError('unsafe_resume')
                    cap=min(scope['bytes'],self.allowance(key,used,prior))
                    ticket=ledger.reserve(self.source,run,key,'public',0,limits)
                    print(key,'reserved',ticket,flush=True)
                    time.sleep(ledger.wait_seconds(ticket))
                    try:
                        self.check(scope)
                    except Exception:
                        ledger.finish(ticket,'network_error')
                        raise
                    temp=path.with_suffix('.'+run+'.part')
                    digest=hashlib.sha256()
                    size=0
                    status=None
                    ctype=None
                    location=''
                    state='complete'
                    try:
                        with session.get(url,stream=True,allow_redirects=False,timeout=(12,55)) as response:
                            status=response.status_code
                            ctype=response.headers.get('Content-Type')
                            location=response.headers.get('Location','')
                            if int(response.headers.get('Content-Length') or 0)>cap:
                                state='too_large'
                            else:
                                with temp.open('xb') as stream:
                                    for chunk in response.iter_content(512*1024):
                                        size+=len(chunk)
                                        if size>cap:
                                            state='too_large'
                                            break
                                        digest.update(chunk)
                                        stream.write(chunk)
                                        if size//(50<<20)!=(size-len(chunk))//(50<<20):
                                            print(key,'MB',size//1000000,flush=True)
                                            self.check(scope)
                    except (requests.exceptions.SSLError,requests.ConnectTimeout) as exc:
                        ledger.finish(ticket,'network_error')
                        print(key,'TLS or connect failure',type(exc).__name__,flush=True)
                        return 'network_error'
                    except requests.RequestException as exc:
                        print(key,'interrupted',type(exc).__name__,size,flush=True)
                        if status is None:
                            raise WorkerError('unsafe_resume') from None
                        state='incomplete'
                    fp=ResponseFingerprint.from_digest(execution_id=run,usage_id=ticket,
                       format='pbf' if key in PACKS else 'binary',parser_version='map_pack.v1',
                       http_status=status,content_type=ctype,byte_count=size,body_state=state,
                       sha256=digest.hexdigest() if state=='complete' else None)
                    self.audit(scope,actor,str(uuid4()),self.source+'_receive',
                               dict(fp.model_dump(mode='json'),channel=key,grant=scope['revision']))
                    print(key,status,size,state,flush=True)
                    if state!='complete' or status!=200 or not size:
                        reason='response_limit' if state=='too_large' else 'network_error' if state=='incomplete' else 'http_error'
                        ledger.finish(ticket,reason)
                        if temp.is_file():
                            temp.unlink()
                        if state=='complete' and status in (301,302,307,308) and location:
                            target=urljoin(url,location)
                            print(key,'redirect',urlsplit(target).hostname,urlsplit(target).path[:110],flush=True)
                            if self.permitted_url(key,target) and target!=url:
                                url=target
                                continue
                        return 'refused' if status in (401,403,429) else reason
                    self.check(scope)
                    with temp.open('rb') as candidate:
                        head=candidate.read(150)
                    valid=(b'OSMHeader' in head if key in PACKS else
                           head.startswith(b'PK') if path.suffix=='.zip' else head.lstrip().startswith(b'{'))
                    if not valid:
                        self.audit(scope,actor,str(uuid4()),self.source+'_reject',dict(usage=ticket,
                            rejection=ResponseRejection(stage='content',code='response_format').model_dump(mode='json')))
                        ledger.finish(ticket,'format_error')
                        temp.unlink()
                        return 'format_error'
                    os.replace(temp,path)
                    ledger.finish(ticket,'ok')
                    return 'ok'
            return 'redirect_rejected'


def instance():
    from dev_local_owner import DevLocalOwner
    import windows_dev as w
    directory=w.local_workspace(create=False)
    connection=w.validate_local(directory)
    owner=DevLocalOwner(directory,read_only=True)
    def verify(con):
        current=owner._current(con)
        return current if owner._reusable(con,current,connection,datetime.now(timezone.utc)) else None
    return MapAssets(owner,connection,verify)


def fetch(keys):
    assets=instance()
    denied=set()
    for key in keys:
        host=urlsplit(policy.URLS[key]).hostname
        if host in denied:
            print(key,'host unavailable',flush=True)
            continue
        try:
            result=assets.load(key)
        except WorkerError as exc:
            result=exc.code
        print(key,result,flush=True)
        if result in ('refused','network_error','unsafe_resume'):
            denied.add(host)


if __name__=='__main__':
    fetch(sys.argv[1:])
