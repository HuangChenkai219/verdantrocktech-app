"""Recurring temporary-lead checks in the existing Windows owner host."""
from datetime import datetime, timedelta, timezone
from threading import Event, RLock, Thread
from uuid import uuid4, UUID
import os

from fastapi import Body,Request
import d4_workspaces as ws
from dev_company_records import installed,seal,unseal
from dev_refresh_review import MARKETS, allowed, decision, provider, admissions, reference, LIMITS
from dev_refresh_sources import Batch
from dev_cidb import renewal_due
from verdantrock_leads.api.auth import ApiError
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.lead_collection.contracts import fingerprint

UTC=timezone.utc
DAY=timedelta(days=1)
STATE='lead-refresh-v1.dpapi'
TRANSIENT={'task_timeout','provider_error','http_500','http_502','http_503','http_504'}
MANUAL={'unsafe_resume','http_403','http_404','http_429','captcha','response_format','source_version_changed',
        'authorization_scope','authorization_expired','authorization_revoked','emergency_stopped','plan_paused',
        'authorization_missing','protected_database','interrupted','request_budget','frequency_limit'}


def initial():
    return dict(settings=dict(enabled=True,paused=False,hours=24,days=3,sources={cc:True for cc in MARKETS}),
                revision=0,last=None,next=None,manual=None,running=None,sources={},history=[],commands={},problem=None)


def settings(value):
    if not isinstance(value,dict) or set(value)!=set(initial()['settings']):raise ValueError()
    channels=value['sources']
    if (not isinstance(channels,dict) or set(channels)!=set(MARKETS)
            or any(type(v) is not bool for v in [*channels.values(),value['enabled'],value['paused']])
            or type(value['hours']) is not int or value['hours'] not in (6,12,24)
            or type(value['days']) is not int or not 1<=value['days']<=14):
        raise ValueError()
    return value


def schedule(now,hours):
    # Slots anchored at 09:00 China time, catch up once, no backlog fan-out.
    anchor=now.astimezone(UTC).replace(hour=1,minute=0,second=0,microsecond=0)
    step=timedelta(hours=hours)
    return anchor+((now-anchor)//step+1)*step


def due(expiry,now,days):
    return renewal_due(expiry-30*DAY,now,datetime.max.replace(tzinfo=UTC),days)


def active(cfg,cc=None):
    return cfg['enabled'] and not cfg['paused'] and (cfg['sources'][cc] if cc else any(cfg['sources'].values()))


def result(wanted,refs,errors,requests,now):
    remaining=len(wanted)-len(refs)
    reason=next((e for e in errors if e in MANUAL),errors[0] if errors else 'unmatched' if remaining else '')
    retry=bool(remaining and reason in TRANSIENT)
    return dict(success=len(refs),changed=sum(ref['changed'] for ref in refs.values()),
                failed=remaining if retry else 0,review=0 if retry else remaining,reason=reason,
                requests=requests,at=now.isoformat(),retry=retry)


def binding(directory):
    return 'lead-refresh:v1:'+directory.name


def background(directory):
    path=ws.safe_path(directory/STATE)
    if not path.is_file():return False
    data=unseal(path,binding(directory))
    return bool(data.get('running') or (active(settings(data['settings'])) and data.get('valid_through')
                                        and data['valid_through']>datetime.now(UTC).isoformat()))


class Engine:
    def __init__(self,ops):
        self.ops=ops
        self.root=ops.owner.directory
        self.clock=ops.worker.clock
        self.lock=RLock()
        self.stop=Event()
        self.wake=Event()
        self.problem=None
        self.thread=None
        self.checking=False

    def load(self):
        file=ws.safe_path(self.root/STATE)
        return unseal(file,binding(self.root)) if file.is_file() else initial()

    def save(self,data):
        file=ws.safe_path(self.root/STATE)
        tmp=ws.safe_path(self.root/(str(uuid4())+'.refresh'))
        seal(tmp,binding(self.root),data)
        os.replace(tmp,file)

    def grant(self):
        return decision(self.ops.owner,self.ops.worker)

    def already_checked(self,cc,now):
        source={'my':'cidb','vn':'vn_provincial','cn':'cn_gd_readymix'}[cc]
        with self.ops.worker.store.connect() as db:
            # Respect an attended online check earlier in the same UTC day.
            return db.execute("""SELECT count(*) FROM provider_usage WHERE provider=?
                   AND substr(created_at,1,10)=?""",(source,now.astimezone(UTC).date().isoformat())).fetchone()[0]>=LIMITS[cc]

    def inventory(self,grant,cc):
        p=provider(cc,self.ops.owner,self.ops.connection)
        scope,actor=p.authorize()
        section=allowed(p,cc,grant,scope)
        p.check(scope)
        with p.management.connect() as db:
            company=installed(p.owner.directory,p.owner._current(db))
        if not company:raise WorkerError('protected_database')
        protected=set(company.directory(cc))
        stored=admissions(p,cc,actor)
        subset={}
        for eid in section['targets']:
            value=stored.get(eid)
            if not value or value.get('held') or cc+':'+eid in protected:continue
            ref=reference(cc,value)
            if ref.get('grant')==scope['revision']:subset[eid]=datetime.fromisoformat(ref['until'])
        return subset

    def describe(self):
        with self.lock:
            data=self.load()
        try:
            grant=self.grant()
            authorized=True
        except WorkerError as error:
            authorized=False
            data['problem']=error.code
        if self.problem:data['problem']=self.problem
        cfg=data['settings']
        running=data['running']
        sources={}
        for cc in MARKETS:
            group=data['sources'].get(cc,{})
            count=len(grant['sources'][cc]['targets']) if authorized else None
            sources[cc]=dict(count=group.get('count',count),pending=group.get('pending'),held=len(group.get('held',[])),
                             expiry=group.get('expiry'),trigger=group.get('trigger'),checked=group.get('checked'),
                             last=group.get('last'),status=group.get('status'),limit=LIMITS[cc],
                             valid=grant['sources'][cc]['end'] if authorized else None,
                             result=group.get('result'))
        return dict(authorized=authorized,settings=cfg,revision=data['revision'],last=data['last'],
                    next=data['next'] if active(cfg) and authorized else None,
                    running=running['cc'] if running else 'queued' if data['manual'] or self.checking else None,
                    sources=sources,problem=data['problem'],history=data['history'][-12:][::-1])

    def command(self,key,body):
        if str(UUID(key))!=key or not isinstance(body,dict):raise ValueError()
        with self.lock:
            data=self.load()
            digest=fingerprint(body)
            if key in data['commands']:
                if data['commands'][key]!=digest:raise ValueError()
                return
            if type(body.get('revision')) is not int or body['revision']!=data['revision']:
                raise WorkerError('revision_conflict')
            if set(body)=={'revision','settings'}:
                cfg=settings(body['settings'])
                if active(cfg):self.grant()
                data['settings']=cfg
                data['manual']=None
                data['next']=None
            elif set(body)=={'revision','now'} and body['now'] is True:
                self.grant()
                if not active(data['settings']) or data['manual'] or data['running'] or self.checking:raise WorkerError('plan_paused')
                data.update(manual=key,next=None)
            else:raise ValueError()
            data['revision']+=1
            data['commands'][key]=digest
            data['commands']=dict(list(data['commands'].items())[-64:])
            self.save(data)
        self.wake.set()

    def alive(self,cc,rev):
        if self.stop.is_set():return False
        with self.lock:
            data=self.load()
            return data['revision']==rev and active(data['settings'],cc)

    def dispatch(self,grant,cc,run,wanted,rev):
        batch=Batch(self.ops.owner,self.ops.connection,grant,cc,run,lambda:self.alive(cc,rev))
        try:
            rows=batch.collect()
            refs=batch.apply(rows,wanted)
            return refs,batch.errors,len(batch.attempts)
        except Exception as exc:
            return {},[getattr(exc,'code','handler_failed')],len(batch.attempts)

    def tick(self):
        with ws.file_lock(self.root/'lead-refresh-run.lock'):
            try:self.check()
            finally:self.checking=False

    def check(self):
        with self.lock:
            data=self.load()
            now=self.clock()
            cfg=data['settings']
            rev=data['revision']
            manual=data['manual']
            if not active(cfg) and not data['running']:return
            if not data['running'] and data['next'] and datetime.fromisoformat(data['next'])>now:return
            grant=self.grant()
            if data.get('grant')!=grant['revision']:
                data.update(grant=grant['revision'],sources={},running=None)
            if data['running']:
                # The outer OS lock proves the originating process released its lease.
                # Never issue a second request for an indeterminate dispatch.
                old=data['running']
                record=data['sources'][old['cc']]
                record.update(blocked=True,status='interrupted',result=result(range(old['count']),{},
                              ['interrupted'],None,now))
                data['running']=None
                self.save(data)
            if not active(cfg):return
            self.checking=True
            data.update(valid_through=max(s['end'] for s in grant['sources'].values()),
                        manual=None,problem=None,next=None)
            self.save(data)
        for cc in MARKETS:
            if not active(cfg,cc):continue
            if not self.alive(cc,rev):
                return
            try:
                with ws.file_lock(self.root/'dev-standing-review.lock'):
                    self.source(grant,cc,rev,cfg,manual)
            except ws.WorkspaceError as exc:
                if str(exc)=='workspace_busy':
                    with self.lock:
                        data=self.load()
                        if rev==data['revision']:
                            data.update(manual=manual,next=(now+timedelta(minutes=5)).isoformat(),problem='busy')
                            self.save(data)
                    return
                raise
            except Exception as exc:
                reason=getattr(exc,'code','handler_failed')
                with self.lock:
                    data=self.load()
                    group=data['sources'].setdefault(cc,{})
                    count=len(grant['sources'][cc]['targets'])
                    group.update(status=reason,count=count,checked=now.isoformat(),pending=None,
                                 result=result(range(count),{},[reason],None if data['running'] else 0,now))
                    if data['running']:group.update(blocked=True)
                    data['running']=None
                    self.save(data)
        with self.lock:
            data=self.load()
            if data['revision']==rev:
                data.update(last=self.clock().isoformat(),next=schedule(self.clock(),cfg['hours']).isoformat())
                self.save(data)

    def source(self,grant,cc,rev,cfg,manual):
        inventory=self.inventory(grant,cc)
        now=self.clock()
        waiting={k for k,t in inventory.items() if due(t,now,cfg['days'])}
        wanted=set(inventory) if manual else waiting.copy()
        def summary(group):
            expiry=min(inventory.values(),default=None)
            group.update(checked=now.isoformat(),count=len(inventory),expiry=expiry.isoformat() if expiry else None,
                trigger=(expiry-cfg['days']*DAY).isoformat() if expiry else None,
                pending=sum(due(t,now,cfg['days']) for t in inventory.values()))
        with self.lock:
            data=self.load()
            if data['revision']!=rev:return
            group=data['sources'].setdefault(cc,{})
            summary(group)
            if not manual and group.get('result',{}).get('retry'):
                # A failed attended verification can precede the actual renewal window.
                # Retry the missed identities once on the next UTC day. Keep their
                # original deadline even when an early verification cannot complete.
                retry_ids=group.get('retry_ids')
                if retry_ids is None and group['result']['failed']==len(inventory):
                    retry_ids=list(inventory)
                wanted.update(set(retry_ids or ()) & set(inventory))
            if not manual:
                wanted.difference_update(group.get('held',[]))
            if group.get('blocked') and not manual:
                self.save(data)
                return
            if not manual and wanted:
                # Never spend a request when a parent expiry would cap the new projection at the old deadline.
                cutoff=datetime.fromisoformat(grant['sources'][cc]['end'])
                if all(inventory[k]>=cutoff for k in wanted):
                    group.update(status='authorization_scope',result=result(wanted,{},['authorization_scope'],0,now))
                    self.save(data)
                    return
            if not wanted:
                group['status']='review' if group.get('held') else 'ready'
                self.save(data)
                return
            if group.get('day')==now.astimezone(UTC).date().isoformat() or self.already_checked(cc,now):
                if manual:group['status']='frequency_limit'
                self.save(data)
                return
            run=str(uuid4())
            group.update(day=now.astimezone(UTC).date().isoformat(),status='running')
            data['running']=dict(cc=cc,id=run,count=len(wanted))
            self.save(data)
        refs,errors,requests=self.dispatch(grant,cc,run,wanted,rev)
        done=self.clock()
        receipt=result(wanted,refs,errors,requests,done)
        with self.lock:
            data=self.load()
            group=data['sources'][cc]
            if data['running']['id']!=run:raise WorkerError('operation_conflict')
            if refs:
                group['last']=done.isoformat()
                inventory.update({k:datetime.fromisoformat(r['until']) for k,r in refs.items()})
            summary(group)
            retries=0 if manual else group.get('retries',0)
            blocked=bool(receipt['review'] or (receipt['retry'] and retries>=1))
            if blocked and receipt['failed']:
                receipt['review']=receipt['failed']
                receipt.update(failed=0,retry=False)
            held=set(group.get('held',[]))-set(refs)
            missing=wanted-set(refs)
            if blocked and receipt['reason'] not in ('frequency_limit','plan_paused','emergency_stopped','request_budget'):
                # An optional pre-window check is not a reason to suppress the due cycle.
                if receipt['reason'] in TRANSIENT:
                    held.update(waiting & missing)
                else:
                    held.update(missing)
            group['retry_ids']=sorted(missing) if receipt['retry'] else []
            group.update(result=receipt,status='review' if held or blocked else 'retry' if receipt['retry'] else 'ready',
                         held=sorted(held),blocked=False,retries=retries+1 if receipt['retry'] else 0)
            data['running']=None
            data['history']=(data['history']+[dict(cc=cc,manual=bool(manual),**receipt)])[-24:]
            self.save(data)

    def start(self):
        def loop():
            while not self.stop.is_set():
                self.wake.clear()
                try:
                    self.tick()
                    self.problem=None
                except Exception as exc:
                    self.problem=getattr(exc,'code','maintenance_unavailable')
                self.wake.wait(30)
        self.thread=Thread(target=loop,name='lead-refresh',daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()
        self.wake.set()
        if self.thread:self.thread.join()


def install(app,ops,require,respond):
    engine=Engine(ops)
    app.state.lead_refresh=engine

    @app.get('/v1/lead-refresh')
    def status(request:Request):
        require('read')(request)
        return respond(engine.describe())

    @app.post('/v1/lead-refresh')
    def configure(request:Request,body:dict=Body(...)):
        require('write')(request)
        try:
            engine.command(request.headers.get('idempotency-key',''),body)
        except (ValueError,TypeError):
            raise ApiError('invalid_input',422) from None
        except WorkerError as exc:
            raise ApiError(exc.code,409) from None
        return respond(engine.describe())
