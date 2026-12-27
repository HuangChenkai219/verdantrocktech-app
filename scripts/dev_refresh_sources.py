"""Bounded re-acquisition of existing, temporary facts. No discovery or insert lane."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os

import d4_workspaces as ws
from dev_refresh_identity import (safe_match,compare,material_bytes,source_row,cidb_proof)
from dev_company_records import installed
from dev_refresh_review import (provider, decision, allowed, admissions, reference, anchor,
                                ROUTES, LIMITS, REFS)
from dev_vn_provincial_scan import project, _page_count
from verdantrock_leads.lead_collection.cidb import pages, parse_pages, combine_editions
from verdantrock_leads.lead_collection.china import extract, resolve
from verdantrock_leads.lead_collection.contracts import fingerprint
from verdantrock_leads.lead_collection.router import CountrySourceRouter
from verdantrock_leads.lead_collection.vn_provincial import parse_table, registration
from verdantrock_leads.lead_collection.vn_yellow import overlay
from verdantrock_leads.worker.contracts import WorkerError


def malaysia(batch):
    day=batch.now().astimezone(timezone(timedelta(hours=8))).date()
    def edition(name,year):
        def parse(raw):
            rows,stats=parse_pages(pages(raw,batch.update,edition=year),day,edition=year)
            if not stats['entries'] or not stats['products']:raise ValueError()
            return rows,stats
        return batch.read(name,parse) or ([],{})
    rows,stats=edition('book',2025)
    old,past=edition('book2024',2024)
    if rows and old:
        rows,_=combine_editions(rows,stats,old,past,day)
    elif not rows:
        rows=old
    return rows


def zhanjiang(batch):
    # The published attachment has its own recurring decision, not a second use of
    # the original one-shot ticket. Keep source attribution even for matching rows.
    table=batch.read('zj_xls',lambda b:extract('zj_xls',b)) or []
    history=batch.read('zj_history',lambda b:extract('zj_history',b)) or []
    extra=batch.read('zj_published_xls',lambda b:extract('zj_xls',b)) or []
    def facts(row):
        return {k:v for k,v in row.items() if k!='number'}
    if extra:
        table=[next((r for r in table if facts(r)==facts(x)),dict(x,publication='zj_published_xls'))
               for x in extra]
    return resolve(table+history,ROUTES['cn'])[0]


def sonla_dataset(channel):
    """Classify by the portal dataset, including the tax-number search alias."""
    if channel.startswith('phone_'):
        return 'enterprises'
    group=channel.removeprefix('embedded_').removeprefix('search_').partition('_')[0]
    return group if group in ('registration','conformity','enterprises') else None


SONLA_QUERIES={
    'conformity':('',),
    'registration':('concrete','cement','brick','mortar','du','hoa','binhan'),
    'enterprises':('concrete','cement','du'),
}


def sonla_prefix(group,term):
    return ('search_'+group+'_'+term if term else group)+'_'


def sonla(batch):
    # Reacquire current public pages. Neither the retired production link nor the
    # fixed local sample can provide a new observation.
    stamps,seen,register,notices={},{},[],[]
    def read(key,group,page):
        def parse(raw):
            text=raw.decode('utf-8-sig')
            if (group in ('registration','enterprises') and key.startswith(('phone_','search_'))
                    and 'form_detail_data' in text and 'table-bordered' in text and '<td' not in text.lower()):
                return 1,[]
            rows=parse_table(raw,group,page)
            signature=fingerprint([list(row[1:]) for row in rows])
            family=key.rsplit('_',1)[0]
            if rows and (family,signature) in seen:raise ValueError()
            seen[family,signature]=True
            return _page_count(text),rows
        hit=batch.read(key,parse)
        if not hit:return 1
        count,rows=hit
        url=batch.p.endpoint(key)
        stamps[url]=batch.receipts[key]['received']
        if group=='conformity':
            notices.extend((row,url) for row in rows)
        else:
            register.extend(r for row in rows if (r:=registration(row,url,contact=group=='enterprises')))
        return count

    for group,terms in SONLA_QUERIES.items():
        for term in terms:
            prefix=sonla_prefix(group,term)
            last=read(prefix+'1',group,1)
            for page in range(2,min(last,500)+1):
                read(prefix+str(page),group,page)
                if batch.full:break
    for page in (143,377,293,46,399,395,258):
        read('registration_'+str(page),'registration',page)
    read('embedded_enterprises_12','enterprises',12)
    phones={r['tax_id'] for r in register if r['phone']}
    lookups={r['tax_id'] for r in register if len(r['tax_id'])==10 and r['tax_id'] not in phones
             and fingerprint(['VN',r['tax_id']]) in batch.by_anchor}
    batch.p.authorized_lookups=set() if 'enterprises' in batch.unavailable else {'phone_'+tax for tax in lookups}
    for key in sorted(batch.p.authorized_lookups):
        read(key,'enterprises',1)
    unique={}
    for r in register:
        unique.setdefault(tuple(r[k] for k in ('tax_id','name','address','phone','email','business')),r)
    entries=project(list(unique.values()),notices,stamps,None,[],{})
    result={}
    for row,_,_ in entries:
        if not row.get('tax_id'):continue
        token=anchor(row)
        if token not in batch.by_anchor:continue
        before=result.get(token)
        merged=overlay(before,row)
        if before:
            for attr in ('notices','aliases','sources'):
                merged[attr]=list(dict.fromkeys(before.get(attr,[])+row.get(attr,[])))
        result[token]=merged
    return list(result.values())


def committed_update(owner,worker,grant,cc,run,count):
    """Return verified commit evidence, None for absence or False for conflicting evidence."""
    sub=grant['sources'][cc]
    source={'my':'cidb','vn':'vn_provincial','cn':'cn_gd_readymix'}[cc]
    action=source+'_formal_admit'
    actor=grant['binding']['owner']
    with owner.service.connect() as db:
        user=owner._current(db)
        if not user or user['id']!=actor:return False
        receipt=db.execute("""SELECT c.digest,c.result,a.at FROM commands c JOIN audit a
            ON a.actor=c.actor AND a.target=c.operation_id
            WHERE c.actor=? AND c.operation_id=? AND a.action=? AND a.result='success'""",
            (actor,run,action)).fetchone()
        if not receipt:
            command=db.execute('SELECT 1 FROM commands WHERE actor=? AND operation_id=?',(actor,run)).fetchone()
            audit=db.execute('SELECT 1 FROM audit WHERE actor=? AND target=? AND action=? AND result=?',
                             (actor,run,action,'success')).fetchone()
            return False if command or audit else None
        saved=json.loads(receipt['result'])
        if (saved.get('maintenance') is not True or saved.get('id')!=run or saved.get('added')!=0
                or saved.get('targets')!=count or not 0<saved.get('writes',0)<=count):return False
        refs={}
        for eid,value in db.execute("SELECT natural_key,value FROM objects WHERE kind=? AND owner=?",
                                    ('formal_lead_admission_'+cc,actor)):
            ref=reference(cc,json.loads(value))
            if not ref or ref.get('run')!=run:continue
            if (eid not in sub['targets'] or ref.get('grant')!=sub['parent']
                    or ref.get('maintenance')!=grant['revision']):return False
            refs[eid]=ref
        expected=fingerprint(dict(action=action,target=None,payload=dict(refs=refs),revision=None))
        if receipt['digest']!=expected or len(refs)!=saved['writes']:return False
        with worker.store.connect() as con:
            usages={ticket:(key,status) for ticket,key,status in con.execute(
                'SELECT id,operation,status FROM provider_usage WHERE provider=? AND run_id=?',(source,run))}
        if len(usages)!=saved.get('requests'):return False
        received={}
        for (raw,) in db.execute("""SELECT value FROM objects WHERE owner=? AND kind=?
                    AND json_extract(value,'$.execution_id')=?""",(actor,source+'_receive',run)):
            row=json.loads(raw)
            ticket=row.get('usage_id')
            if (row.get('body_state')=='complete' and row.get('http_status')==200
                    and usages.get(ticket)==(row.get('channel'),'ok') and row.get('body_sha256')):
                if ticket in received:return False
                received[ticket]=row['body_sha256']
        for ref in refs.values():
            tickets=ref.get('usage',[])
            if not tickets or not set(tickets)<=received.keys():return False
            if fingerprint([received[t] for t in tickets])!=ref['source_digest']:return False
        return refs,receipt['at'],len(usages)


class Batch:
    def __init__(self,owner,connection,grant,cc,run,enabled):
        self.cc,self.run,self.enabled,self.grant=cc,run,enabled,grant
        self.p=p=provider(cc,owner,connection)
        # Background receipts use the normal short IMMEDIATE transaction. An
        # EXCLUSIVE lock queued behind a directory reader can block session reads.
        p.writer=owner.service
        self.now=p.worker.clock
        self.scope,self.actor=p.authorize()
        self.sub=allowed(p,cc,grant,self.scope)
        self.stored=admissions(p,cc,self.actor)
        self.by_anchor={v['anchor']:k for k,v in self.sub['targets'].items()}
        self.receipts,self.errors,self.seen={},[],set()
        self.halt=False
        self.challenges=set()
        self.unavailable=set()
        self.identity_proofs={}
        if cc=='cn':
            p.plan(self.scope)
            p.endpoint=lambda k:ROUTES['cn'][k]
        else:
            router=CountrySourceRouter.plan_cidb if cc=='my' else CountrySourceRouter.plan_vietnam
            router(ws.ROOT/'config',country_code=cc.upper(),provider=p.source)
        self.fetch,self.attempts=p.fetcher(self.scope,self.actor,run,self.update,maintenance=self)

    def fence(self):
        if not self.enabled():raise WorkerError('plan_paused')
        current=decision(self.p.owner,self.p.worker)
        if current['revision']!=self.grant['revision']:raise WorkerError('authorization_revoked')
        allowed(self.p,self.cc,current,self.scope)
        self.p.check(self.scope)

    def update(self,stage,count):
        if not self.enabled():raise WorkerError('plan_paused')

    def reserve(self,db,source,operation):
        if source!=self.p.source or (self.cc!='vn' and operation not in ROUTES[self.cc]):
            raise WorkerError('authorization_scope')
        today=self.now().astimezone(timezone.utc).date().isoformat()
        # Share the original ledger, operation names and UNKNOWN fences with manual work.
        used,duplicate=db.execute("""SELECT count(*),max(operation=?) FROM provider_usage
              WHERE provider=? AND substr(created_at,1,10)=?""",(operation,source,today)).fetchone()
        if duplicate:raise WorkerError('frequency_limit')
        if used>=LIMITS[self.cc]:raise WorkerError('request_budget')

    def check_challenge(self,key,raw):
        if not raw.startswith(b'%PDF-') and any(t in raw[:32768].lower() for t in
                        (b'recaptcha',b'captcha challenge',b'cf-chl-',b'verify you are human')):
            self.challenges.add(key)

    def received(self,key,ticket,status,digest,*,received_at):
        with self.p.management.connect() as db:
            old=db.execute("""SELECT json_extract(value,'$.body_sha256') FROM objects
                WHERE kind=? AND owner=? AND json_extract(value,'$.channel')=?
                AND json_extract(value,'$.http_status')=200 AND json_extract(value,'$.execution_id')!=?
                ORDER BY rowid DESC LIMIT 1""",(self.p.source+'_receive',self.actor.employee_id,key,self.run)).fetchone()
        self.receipts[key]=dict(ticket=ticket,status=status,digest=digest,received=received_at,
                                version='first' if not old else 'same' if old[0]==digest else 'new')

    @property
    def full(self):
        return self.halt or len(self.attempts)>=LIMITS[self.cc]

    def read(self,key,parse):
        if key in self.seen or self.full:return None
        family=sonla_dataset(key) if self.cc=='vn' else None
        if family and family in getattr(self,'unavailable',set()):return None
        self.seen.add(key)
        try:
            raw=self.fetch(key)
        except WorkerError as exc:
            code=exc.code
            status=self.receipts.get(key,{}).get('status')
            if status and status!=200:code='http_'+str(status)
            if family and ((status and 500<=status<600) or code in ('provider_error','task_timeout','unsafe_resume')):
                # Also stop sibling page and tax lookups after an indeterminate request.
                self.unavailable.add(family)
                if len(self.unavailable)>=3:self.halt=True
            if code=='response_format' and key in self.challenges:code='captcha'
            if code in ('captcha','http_403','http_429','request_budget','authorization_scope','authorization_revoked',
                        'authorization_expired','emergency_stopped','plan_paused','frequency_limit'):
                self.halt=True
            self.errors.append(code)
            return None
        proof=self.receipts[key]
        if proof['status']!=200 or sha256(raw).hexdigest()!=proof['digest']:
            raise WorkerError('source_version_changed')
        challenge=key in self.challenges
        try:
            if challenge:raise ValueError()
            return parse(raw)
        except (ValueError,TypeError,KeyError,IndexError,UnicodeError,RuntimeError):
            self.p.reject(self.scope,self.actor,self.run,proof['ticket'])
            self.errors.append('captcha' if challenge else 'response_format')
            if challenge:self.halt=True
            return None

    def collect(self):
        self.fence()
        return {'my':malaysia,'vn':sonla,'cn':zhanjiang}[self.cc](self)

    def material(self,cc,eid,row):
        ref=reference(cc,self.stored[eid])
        if ref['grant']!=self.scope['revision'] or self.stored[eid].get('held'):return None
        prev=source_row(self.p,cc,self.scope,eid,ref,self.now)
        proof=ref.get('identity_proof') or getattr(self,'identity_proofs',{}).get(eid)
        token=self.sub['targets'][eid]['anchor']
        if not row.get('cidb') and cc=='my':return None
        body=material_bytes(cc,row)
        matched,changed=compare(cc,eid,row,token,ref,body,prev,proof)
        if not matched:return None
        if cc=='my':
            urls={v['source'].split('#')[0] for v in row['cidb']['evidence']}
            if prev and not {v['source'].split('#')[0] for v in prev['cidb']['evidence']}<=urls:
                return None
            channels=[k for k,url in ROUTES['my'].items() if url in urls]
            if len(channels)!=len(urls):return None
        else:
            urls=set(row['sources'])
            channels=[k for k in self.receipts if self.p.endpoint(k) in urls]
            if len(channels)!=len(urls):return None
        if not channels:return None
        proofs=[self.receipts[k] for k in channels]
        if any(r['status']!=200 or r['received']>self.now() or not r.get('digest') for r in proofs):return None
        received=min(r['received'] for r in proofs)
        until=min(received+timedelta(days=self.scope['retention_days']),datetime.fromisoformat(self.sub['end']))
        if until<=self.now() or until<=datetime.fromisoformat(ref['until']):return None
        original=ref.get('original_at',self.sub['targets'][eid]['until'])
        if 'original_at' not in ref:
            end=datetime.fromisoformat(original)
            original=(end-timedelta(days=self.scope['retention_days'])).isoformat() if end<datetime.fromisoformat(self.sub['end']) else None
        return body,dict(grant=self.scope['revision'],run=self.run,until=until.isoformat(),
            original_at=original,received_at=received.isoformat(),changed=changed,
            versions=[p['version'] for p in proofs],
            source_digest=fingerprint([p['digest'] for p in proofs]),usage=[p['ticket'] for p in proofs],
            maintenance=self.grant['revision'])

    def apply(self,rows,wanted,*,preview=False):
        cc,p=self.cc,self.p
        self.fence()
        candidates={}
        for row in rows:
            eid=self.by_anchor.get(anchor(row))
            if eid in wanted:
                candidates.setdefault(eid,[]).append(dict(row,enterprise_id=eid))
        refs={}
        with p.management.connect() as db:
            company=installed(p.owner.directory,p.owner._current(db))
        if not company:raise WorkerError('protected_database')
        archived=set(company.directory(cc))
        for eid,items in candidates.items():
            if len(items)!=1 or cc+':'+eid in archived:continue
            result=self.material(cc,eid,items[0])
            if result is None:continue
            body,ref=result
            if not preview:
                path=p.store_blob(self.scope,eid,body)
                stamp=datetime.fromisoformat(ref['received_at']).timestamp()
                os.utime(path,(stamp,stamp))
                ref.update(file=path.stem,sha256=sha256(path.read_bytes() if cc=='my' else body).hexdigest())
            if cc=='my':
                ref['book_hash']=ref['source_digest']
                if not preview:ref['identity_proof']=cidb_proof(items[0],ref)
            if cc=='cn':
                ref.update(enterprise_id=eid,country_code='CN',provider=p.source)
                if 'zj_published_xls' in items[0]['channels']:ref['additional_grant']=self.sub['attachment']
            refs[eid]=ref
        if not refs or preview:return refs
        self.fence()
        def commit(db):
            with p.worker.store.connect() as con:
                p.worker._emergency_gate(con,p.source)
                used={ticket for record in refs.values() for ticket in record['usage']}
                for channel,receipt in self.receipts.items():
                    if receipt['ticket'] not in used:continue
                    if not db.execute("""SELECT 1 FROM objects WHERE kind=? AND owner=?
                            AND json_extract(value,'$.execution_id')=? AND json_extract(value,'$.usage_id')=?
                            AND json_extract(value,'$.channel')=? AND json_extract(value,'$.http_status')=200
                            AND json_extract(value,'$.body_sha256')=?""",
                            (p.source+'_receive',self.actor.employee_id,self.run,receipt['ticket'],channel,receipt['digest'])).fetchone():
                        raise WorkerError('source_version_changed')
                    if receipt['status']!=200 or not con.execute(
                        "SELECT 1 FROM provider_usage WHERE id=? AND provider=? AND run_id=? AND operation=? AND status='ok'",
                        (receipt['ticket'],p.source,self.run,channel)).fetchone():
                        raise WorkerError('unsafe_resume')
            if not self.enabled():raise WorkerError('plan_paused')
            for eid,ref in refs.items():
                old=db.execute('SELECT * FROM objects WHERE kind=? AND natural_key=?',
                               ('formal_lead_admission_'+cc,eid)).fetchone()
                if (not old or old['owner']!=self.actor.employee_id or json.loads(old['value'])!=self.stored[eid]
                        or p.worker.clock()>=datetime.fromisoformat(ref['until'])):
                    raise WorkerError('source_version_changed')
                value=dict(self.stored[eid],**{REFS[cc]:ref}) if REFS[cc] else ref
                p.management._update(db,p.management._row(old),value)
            return dict(id=self.run,maintenance=True,added=0,existing=len(refs),targets=len(wanted),
                        writes=len(refs),requests=len(self.attempts),partial=len(refs)<len(wanted),
                        changed=sum(r['changed'] is True for r in refs.values()),
                        change_unknown=sum(r['changed'] is None for r in refs.values()))
        if getattr(self,'transport',None):self.transport(None,'admitting')
        p.command(self.scope,self.actor,self.run,p.source+'_formal_admit',dict(refs=refs),commit)
        return refs
