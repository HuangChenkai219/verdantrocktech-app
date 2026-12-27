"""Recurring temporary-lead checks in the existing Windows owner host."""
from datetime import datetime, timedelta, timezone
from threading import Event, RLock, Thread
from uuid import uuid4, UUID
import os

from fastapi import Body,Request
import d4_workspaces as ws
from dev_company_records import installed,seal,unseal
from dev_refresh_review import MARKETS, allowed, decision, provider, admissions, reference, LIMITS, ROUTES
from dev_refresh_sources import Batch,SONLA_QUERIES,sonla_dataset,sonla_prefix,committed_update
from dev_refresh_identity import source_row,cidb_proof,eligible
from dev_cidb import renewal_due
from verdantrock_leads.api.auth import ApiError
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.lead_collection.contracts import fingerprint

PROVIDERS={'my':'cidb','vn':'vn_provincial','cn':'cn_gd_readymix'}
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


def next_quota_check(now,hours):
    midnight=now.astimezone(UTC).replace(hour=0,minute=0,second=0,microsecond=0)+DAY
    return schedule(midnight-timedelta(seconds=1),hours)


def due(expiry,now,days):
    return renewal_due(expiry-30*DAY,now,datetime.max.replace(tzinfo=UTC),days)


def active(cfg,cc=None):
    return cfg['enabled'] and not cfg['paused'] and (cfg['sources'][cc] if cc else any(cfg['sources'].values()))


def result(wanted,refs,errors,requests,now):
    remaining=len(wanted)-len(refs)
    reason=next((e for e in errors if e in MANUAL),errors[0] if errors else 'unmatched' if remaining else '')
    retry=bool(remaining and reason in TRANSIENT)
    return dict(success=len(refs),changed=sum(ref['changed'] is True for ref in refs.values()),
                change_unknown=sum(ref['changed'] is None for ref in refs.values()),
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
        source=PROVIDERS[cc]
        with self.ops.worker.store.connect() as db:
            # Respect an attended online check earlier in the same UTC day.
            return db.execute("""SELECT count(*) FROM provider_usage WHERE provider=?
                   AND substr(created_at,1,10)=?""",(source,now.astimezone(UTC).date().isoformat())).fetchone()[0]>=LIMITS[cc]

    def outstanding(self,cc,run=None):
        """Unsettled tickets survive quota resets. Never expose operation names to the UI."""
        with self.ops.worker.store.connect() as db:
            operations=[r[0] for r in db.execute("""SELECT operation FROM provider_usage
                WHERE provider=? AND status IN ('reserved','UNKNOWN') AND (? IS NULL OR run_id=?)""",
                (PROVIDERS[cc],run,run))]
        if cc=='vn':
            groups=[sonla_dataset(key) for key in operations if key]
            # A pending later page does not prevent an independent first request.
            first={sonla_prefix(group,terms[0])+'1' for group,terms in SONLA_QUERIES.items()}
            return sum(bool(group) for group in groups),first<=set(operations)
        # Other tasks share the provider, e.g. Yunfu is not a Zhanjiang operation.
        relevant=[key for key in operations if key in ROUTES[cc]]
        return len(relevant),set(ROUTES[cc])<=set(relevant)

    def inventory(self,grant,cc):
        if cc=='my':self.prepare_identities(grant)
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

    def prepare_identities(self,grant):
        """Upgrade legacy CIDB encrypted-file hashes while projections are still valid.

        Only source-bound organization fingerprints enter the encrypted schedule.
        Do not mutate the original decision, the observed time or admission records.
        """
        data=self.load()
        if data.get('proof_revision')==grant['revision']:return
        cc='my'
        if not active(data['settings'],cc):return
        p=provider(cc,self.ops.owner,self.ops.connection)
        scope,actor=p.authorize()
        sub=allowed(p,cc,grant,scope)
        p.check(scope)
        stored=admissions(p,cc,actor)
        proofs={}
        for eid,target in sub['targets'].items():
            value=stored.get(eid)
            if not value or value.get('held'):continue
            ref=reference(cc,value)
            if not ref or ref.get('identity_proof'):continue
            row=source_row(p,cc,scope,eid,ref,p.worker.clock)
            if row and eligible(cc,row,target['anchor']):
                proofs[eid]=cidb_proof(row,ref)
        p.check(scope)
        with self.lock:
            data=self.load()
            if self.grant()['revision']!=grant['revision'] or not active(data['settings'],cc):return
            data.update(proof_revision=grant['revision'],identity_proofs=proofs)
            self.save(data)

    def check_access(self,grant,cc,now):
        if cc not in MARKETS:raise ValueError()
        if now>=datetime.fromisoformat(grant['sources'][cc]['end']):
            raise WorkerError('authorization_expired')

    def warnings(self,grant,now):
        notices=[]
        for cc in MARKETS:
            end=grant['sources'][cc]['end']
            left=datetime.fromisoformat(end)-now
            if left<=14*DAY:
                notices.append(dict(cc=cc,end=end,expired=left.total_seconds()<=0))
        return sorted(notices,key=lambda r:r['end'])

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
        now=self.clock()
        reservation=data.get('reservation')
        sources={}
        for cc in MARKETS:
            group=data['sources'].get(cc,{})
            count=len(grant['sources'][cc]['targets']) if authorized else None
            valid=grant['sources'][cc]['end'] if authorized else None
            available=bool(valid and now<datetime.fromisoformat(valid) and group.get('status') not in
                           ('authorization_missing','authorization_revoked','authorization_expired','authorization_scope'))
            quota=available and self.already_checked(cc,now)
            count_open,fenced=self.outstanding(cc) if available else (None,False)
            can_reserve=bool(quota and not fenced and not reservation and next_quota_check(now,cfg['hours'])<datetime.fromisoformat(valid))
            reserved=reservation['at'] if reservation and reservation['cc']==cc and available and reservation['grant']==grant['revision'] else None
            sources[cc]=dict(executable=available and not fenced,unconfirmed=count_open,exhausted=quota,reserved=reserved,can_reserve=can_reserve,
                             checked_today=group.get('day')==now.astimezone(UTC).date().isoformat(),count=group.get('count',count),pending=group.get('pending'),held=len(group.get('held',[])),
                             expiry=group.get('expiry'),trigger=group.get('trigger'),checked=group.get('checked'),
                             last=group.get('last'),status=group.get('status'),limit=LIMITS[cc],
                             valid=valid,
                             result=group.get('result'))
        return dict(authorized=authorized,settings=cfg,revision=data['revision'],last=data['last'],
                    warnings=self.warnings(grant,now) if authorized else [],
                    checks=[{k:v for k,v in row.items() if k!='id'} for row in data.get('checks',[])[-14:][::-1]],
                    next=data['next'] if active(cfg) and authorized else None,
                    running=running['cc'] if running else 'queued' if data['manual'] or self.checking else None,
                    sources=sources,problem=data['problem'],history=[{k:v for k,v in row.items() if k not in ('run','phases')} for row in data['history'][-12:][::-1]])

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
                # Recheck changed settings locally without running a pending
                # next-day retry before its slot.
                data['next']=None
                data.pop('manual_source',None)
                pending=data.get('reservation')
                if pending and (not cfg['enabled'] or not cfg['sources'][pending['cc']]):
                    data.pop('reservation',None)
            elif set(body) in ({'revision','now'},{'revision','now','source'}) and body['now'] is True:
                grant=self.grant()
                if not active(data['settings']) or data['manual'] or data['running'] or self.checking:raise WorkerError('plan_paused')
                if 'source' in body:
                    cc=body['source']
                    self.check_access(grant,cc,self.clock())
                    if not active(data['settings'],cc):raise WorkerError('plan_paused')
                    if self.outstanding(cc)[1]:raise WorkerError('unsafe_resume')
                    data['manual_source']=cc
                data['manual']=key
            elif set(body)=={'revision','reserve'}:
                # One requested verification, not a second repeating schedule or a ledger ticket.
                cc=body['reserve']
                now=self.clock()
                grant=self.grant()
                self.check_access(grant,cc,now)
                if (not active(data['settings'],cc) or data.get('reservation') or self.checking
                        or data['running'] or data['manual']):raise WorkerError('plan_paused')
                if self.outstanding(cc)[1]:raise WorkerError('unsafe_resume')
                if not self.already_checked(cc,now):raise WorkerError('invalid_input')
                slot=next_quota_check(now,data['settings']['hours'])
                self.check_access(grant,cc,slot)
                data['reservation']=dict(cc=cc,at=slot.isoformat(),grant=grant['revision'],key=key)
            elif set(body)=={'revision','unreserve'}:
                if not data.get('reservation') or data['reservation']['cc']!=body['unreserve']:
                    raise WorkerError('revision_conflict')
                data.pop('reservation')
            else:raise ValueError()
            if 'now' not in body:
                action=next(k for k in ('reserve','unreserve','settings') if k in body)
                cc=body.get('reserve') or body.get('unreserve')
                item=dict(id=key,action=action,cc=cc,at=self.clock().isoformat())
                if action=='reserve':item['until']=data['reservation']['at']
                if action=='settings':item.update(enabled=active(data['settings']),hours=cfg['hours'],days=cfg['days'])
                data['configuration']=(data.get('configuration',[])+[item])[-100:]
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

    def checkpoint(self,run,ticket,phase):
        # Sparse progress in the existing sealed schedule. Terminal HTTP outcomes
        # already have receipts in the original ledger. No URLs, inputs or bodies.
        with self.lock:
            data=self.load()
            current=data.get('running')
            if not current or current['id']!=run:raise WorkerError('operation_conflict')
            if ticket is None:
                current['write_stage']=phase
            else:
                phases=current.setdefault('phases',{})
                if phase=='settled':phases.pop(str(ticket),None)
                else:phases[str(ticket)]=phase
            self.save(data)

    def committed(self,grant,cc,run,count):
        try:
            return committed_update(self.ops.owner,self.ops.worker,grant,cc,run,count)
        except Exception:
            # Cannot prove or disprove a commit while the receipt store is unavailable.
            # Do not turn a read failure into a second dispatch or block other markets.
            return False

    def recover(self,data,grant,now):
        """The process lock is held. Reconcile local evidence only, never send here."""
        old=data['running']
        cc,run=old['cc'],old['id']
        group=data['sources'][cc]
        count=old['count']
        proof=None
        if old.get('write_stage')=='admitting':
            proof=self.committed(grant,cc,run,count)
        if proof:
            refs,at,n=proof
            record=result(range(count),refs,[],n,datetime.fromisoformat(at))
            record['recovered']=True
            group.update(blocked=bool(record['review']),status='review' if record['review'] else 'ready',
                         last=at,held=sorted(set(group.get('held',[]))-set(refs)))
        else:
            n=None
            if 'phases' in old:
                with self.ops.worker.store.connect() as db:
                    n=db.execute('SELECT count(*) FROM provider_usage WHERE provider=? AND run_id=?',
                                 (PROVIDERS[cc],run)).fetchone()[0]
            record=result(range(count),{},['interrupted'],n,now)
            group.update(blocked=True,status='interrupted')
        record['one_shot']=old.get('one_shot',False)
        self.record(data,record)
        self.save(data)

    @staticmethod
    def record(data,receipt):
        running=data['running']
        phases=running.get('phases',{})
        stages=list(dict.fromkeys(phases.values()))
        write=running.get('write_stage')
        if write=='recovered':receipt['recovered']=True
        if write and not receipt.get('success'):
            stages.append('write_unknown' if write=='admitting' else write)
        if stages:receipt['stages']=stages
        cc=running['cc']
        data['sources'][cc]['result']=receipt
        row=dict(cc=cc,manual=running.get('manual',False),run=running['id'],**receipt)
        if phases:row['phases']=phases
        data['history']=(data['history']+[row])[-24:]
        data['running']=None

    def dispatch(self,grant,cc,run,wanted,rev):
        batch=Batch(self.ops.owner,self.ops.connection,grant,cc,run,lambda:self.alive(cc,rev))
        batch.transport=lambda ticket,phase:self.checkpoint(run,ticket,phase)
        writing=False
        try:
            if cc=='my':
                data=self.load()
                if data.get('proof_revision')==grant['revision']:
                    batch.identity_proofs=data.get('identity_proofs',{})
            rows=batch.collect()
            writing=True
            refs=batch.apply(rows,wanted)
            return refs,batch.errors,len(batch.attempts)
        except Exception as exc:
            reason=getattr(exc,'code','handler_failed')
            if writing:
                proof=self.committed(grant,cc,run,len(wanted))
                if proof:
                    self.checkpoint(run,None,'recovered')
                    return proof[0],batch.errors,proof[2]
                self.checkpoint(run,None,'write_unknown' if proof is False else 'write_failed')
            # A lost response and a local failure without a reservation need different follow-up.
            if reason=='handler_failed' and self.outstanding(cc,run)[0]:
                reason='unsafe_resume'
            return {},[reason],len(batch.attempts)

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
            if (not data['running'] and not manual and data['next'] and datetime.fromisoformat(data['next'])>now
                    and 'checks' in data):return
            grant=self.grant()
            if data.get('grant')!=grant['revision']:
                data.update(grant=grant['revision'],sources={},running=None)
                if data.get('proof_revision')!=grant['revision']:
                    data.pop('proof_revision',None)
                    data.pop('identity_proofs',None)
            if now>=datetime.fromisoformat(grant['sources']['my']['end']):
                data.pop('identity_proofs',None)
            if data['running']:
                # The outer OS lock proves the originating process released its lease.
                # Never issue a second request for an indeterminate dispatch.
                self.recover(data,grant,now)
            if not active(cfg):return
            self.checking=True
            selected=data.pop('manual_source',None) if manual else None
            prior_next=data['next']
            reservation=data.get('reservation')
            if reservation and (reservation['grant']!=grant['revision'] or
                                now>=datetime.fromisoformat(grant['sources'][reservation['cc']]['end'])):
                data.pop('reservation')
                reservation=None
            forecast_only=bool(not manual and prior_next and datetime.fromisoformat(prior_next)>now)
            for group in data['sources'].values():
                if prior_next and (group.get('result') or {}).get('retry') and 'retry_at' not in group:
                    group['retry_at']=prior_next
            data.update(valid_through=max(s['end'] for s in grant['sources'].values()),
                        manual=None,problem=None)
            self.save(data)
        checked=[]
        checked_count=0
        for cc in MARKETS:
            if (selected and cc!=selected) or not active(cfg,cc):continue
            if not self.alive(cc,rev):
                return
            try:
                with ws.file_lock(self.root/'dev-standing-review.lock'):
                    planned=bool(reservation and cc==reservation['cc'] and now>=datetime.fromisoformat(reservation['at']))
                    self.check_access(grant,cc,now)
                    self.source(grant,cc,rev,cfg,manual or planned,forecast_only=forecast_only,planned=planned)
                    checked.append(cc)
                    with self.lock:checked_count+=self.load()['sources'][cc]['count']
            except ws.WorkspaceError as exc:
                if str(exc)=='workspace_busy':
                    with self.lock:
                        data=self.load()
                        if rev==data['revision']:
                            if selected:data['manual_source']=selected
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
                finished=self.clock()
                next_slot=schedule(finished,cfg['hours']).isoformat()
                if prior_next and (forecast_only or selected):next_slot=prior_next
                data.update(last=finished.isoformat(),next=next_slot)
                record=dict(id=str(uuid4()),at=finished.isoformat(),markets=checked,checked=checked_count,
                            expected=sum(1 for cc in MARKETS if active(cfg,cc) and (not selected or selected==cc)),
                            mode='manual' if manual else 'startup' if forecast_only else 'automatic',
                            late=bool(not manual and prior_next and now-datetime.fromisoformat(prior_next)>timedelta(minutes=1)),
                            pending=sum((data['sources'][cc].get('pending') or 0) for cc in checked))
                data['checks']=(data.get('checks',[])+[record])[-30:]
                self.save(data)

    def source(self,grant,cc,rev,cfg,manual,*,forecast_only=False,planned=False):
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
            if forecast_only:
                self.save(data)
                return
            if planned:
                data.pop('reservation',None)
            if not manual and (group.get('result') or {}).get('retry'):
                # A failed attended verification can precede the actual renewal window.
                # Retry the missed identities once on the next UTC day. Keep their
                # original deadline even when an early verification cannot complete.
                retry_ids=group.get('retry_ids')
                if retry_ids is None and group['result']['failed']==len(inventory):
                    retry_ids=list(inventory)
                planned_retry=group.get('retry_at')
                if planned_retry and now<datetime.fromisoformat(planned_retry):
                    wanted.difference_update(retry_ids or ())
                else:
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
                group['status']='review' if group.get('held') else ('retry' if (group.get('result') or {}).get('retry') else 'ready')
                self.save(data)
                return
            if self.outstanding(cc)[1]:
                # An all-source request or an earlier appointment cannot bypass reconciliation.
                # Preserve the original history, execution key and receipt. No new attempt.
                group['status']='review'
                self.save(data)
                return
            if group.get('day')==now.astimezone(UTC).date().isoformat() or self.already_checked(cc,now):
                if manual:group['status']='frequency_limit'
                self.save(data)
                return
            run=str(uuid4())
            group.update(day=now.astimezone(UTC).date().isoformat(),status='running')
            data['running']=dict(cc=cc,id=run,count=len(wanted),manual=bool(manual),one_shot=planned,phases={})
            self.save(data)
        refs,errors,requests=self.dispatch(grant,cc,run,wanted,rev)
        done=self.clock()
        receipt=result(wanted,refs,errors,requests,done)
        receipt['one_shot']=planned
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
            group['retry_at']=next_quota_check(done,cfg['hours']).isoformat() if receipt['retry'] else None
            group.update(result=receipt,status='review' if held or blocked else 'retry' if receipt['retry'] else 'ready',
                         held=sorted(held),blocked=False,retries=retries+1 if receipt['retry'] else 0)
            self.record(data,receipt)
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
