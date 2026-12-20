"""Vietnam Yellow Pages. Manual, separate grant, shared Worker and usage ledger."""
from datetime import datetime, timedelta
from hashlib import sha256
import json
import os
from uuid import uuid4
from urllib.parse import urlsplit
import re

import d4_workspaces as workspaces
from dev_cidb import Certification
import dev_vn_yellow_review as review
from verdantrock_leads.lead_collection.router import CountrySourceRouter
from verdantrock_leads.worker.contracts import WorkerError

CATEGORIES={
    '491959':'https://trangvangvietnam.com/categories/491959/coc-be-tong-ly-tam',
    '3092245':'https://trangvangvietnam.com/categories/3092245/vua-kho-tron-san.html',
    '67210':'https://www.trangvangvietnam.com/categories/67210/be-tong-tuoi-be-tong-thuong-pham.html',
}


class YellowPages(Certification):
    policy_reader=staticmethod(review.current)
    source='vn_yellowpages'
    connect_timeout=15

    def __init__(self,owner,connection,verify):
        super().__init__(owner,connection,verify)
        self.cache=owner.directory/'vn-yellowpages-projections'
        self.links={}

    def endpoint(self,key):
        if key in CATEGORIES:
            return CATEGORIES[key]
        if key in self.links:
            return self.links[key]
        raise WorkerError('authorization_scope')

    def plan(self,scope):
        result=CountrySourceRouter.plan_vietnam(workspaces.ROOT/'config',country_code=scope['country'],provider=scope['provider'])
        if list(result)!=scope['categories'] or tuple(CATEGORIES)!=result:
            raise WorkerError('authorization_scope')
        return result


    def stage_reviewed(self, payload, digest):
        """Local Owner operation only, never served via the HTTP API or an arbitrary path."""
        from verdantrock_leads.lead_collection.vn_yellow import reviewed
        from datetime import timezone
        if sha256(payload).hexdigest()!=digest:
            raise WorkerError('source_version_changed')
        with workspaces.file_lock(self.owner.directory/'dev-standing-review.lock'):
            scope,actor=self.authorize()
            self.check(scope)
            self.plan(scope)
            raw=json.loads(payload.decode('utf-8-sig'))
            observed=datetime.strptime(raw['as_of'],'%Y-%m-%d').replace(tzinfo=timezone(timedelta(hours=8)))
            if raw['country'] not in ('VN','越南','Vietnam') or not observed<=self.worker.clock()<observed+timedelta(days=scope['retention_days']):
                raise WorkerError('source_rights')
            rows=reviewed(raw['records'])
            if not rows:
                raise WorkerError('response_format')
            body=json.dumps(rows,sort_keys=True).encode()
            key='reviewed'
            stamp=observed.isoformat()
            existing=self.cached(scope,key,720)
            if existing and existing!=(observed,body):
                raise WorkerError('source_version_changed')
            if not existing:
                self.audit(scope,actor,str(uuid4()),self.source+'_local',
                           dict(grant=scope['revision'],input_sha256=digest,body_sha256=sha256(body).hexdigest(),
                                observed=stamp,count=len(rows)))
                from verdantrock_leads.lead_collection.contracts import stable_id
                path_id=stable_id('cidb-cache-v1',scope['revision'],key)
                path=self.store_blob(scope,path_id,stamp.encode()+b'\n'+body)
                os.utime(path,(observed.timestamp(),observed.timestamp()))
                os.replace(path,self.path(path_id))
            return len(rows)

    def local_rows(self,scope,actor):
        cached=self.cached(scope,'reviewed',720)
        if not cached:
            return []
        observed,raw=cached
        with self.management.connect() as db:
            proof=db.execute("""SELECT 1 FROM objects WHERE kind=? AND owner=?
                AND json_extract(value,'$.grant')=? AND json_extract(value,'$.body_sha256')=?
                AND json_extract(value,'$.observed')=?""",
                (self.source+'_local',actor.employee_id,scope['revision'],sha256(raw).hexdigest(),observed.isoformat())).fetchone()
        if not proof:
            raise WorkerError('source_version_changed')
        return [dict(row,observed=observed) for row in json.loads(raw)]

    def stored(self,actor):
        from dev_vietnam import KIND
        with self.management.connect() as db:
            return {k:json.loads(v) for k,v in db.execute(
                'SELECT natural_key,value FROM objects WHERE kind=? AND owner=? ORDER BY rowid DESC',
                (KIND,actor.employee_id))}

    def active(self):
        try:
            self.authorize()
            return True
        except WorkerError as exc:
            if exc.code in ('authorization_missing','authorization_expired','authorization_revoked'):
                return False
            raise

    def read(self):
        scope,actor=self.authorize()
        result={}
        for key,master in self.stored(actor).items():
            ref=master.get('yellow_ref')
            if not ref or ref['grant']!=scope['revision'] or datetime.fromisoformat(ref['until'])<=self.worker.clock():
                continue
            raw=self.load_blob(scope,key,ref['file'])
            if sha256(raw).hexdigest()!=ref['sha256']:
                raise WorkerError('source_version_changed')
            row=json.loads(raw)
            if row['enterprise_id']!=key or row['country_code']!='VN':
                raise WorkerError('authorization_scope')
            if all(row.get(k) for k in ('name','address','address_type','company_type','segments')) and (row['phone'] or row['email']):
                result[key]=row
        return result


    def scan(self,scope,actor,run,update):
        """Rebuild the frontier from original receipts. Re-read successes without extending their TTL."""
        from verdantrock_leads.lead_collection.vn_yellow import directory,profile
        plan=self.plan(scope)
        local=self.local_rows(scope,actor)
        with self.worker.store.connect() as db:
            blocked={r[0] for r in db.execute("""SELECT operation FROM provider_usage WHERE provider=?
                AND (status IN ('reserved','UNKNOWN') OR (status!='ok' AND created_at>=?))""",
                (self.source,(self.worker.clock()-timedelta(days=1)).isoformat()))}
        with self.management.connect() as db:
            denied={r[0] for r in db.execute("""SELECT json_extract(value,'$.channel') FROM objects
                WHERE owner=? AND kind=? AND json_extract(value,'$.http_status') IN (401,403,429)""",
                (actor.employee_id,self.source+'_receive'))}
        fetch,attempts=self.fetcher(scope,actor,run,update)
        stats={k:dict(pages=0,records=0,local=0,added=0) for k in plan}
        flags=dict(denied=bool(blocked & denied),pending=0,review=0,cached=0)
        details={}
        rows=[]
        def get(key,parse):
            hit=self.cached(scope,key,720)
            if not hit:
                if key in blocked or flags['denied'] or len(attempts)>=100:
                    flags['pending']+=1
                    return
                try:
                    fetch(key)
                except WorkerError as exc:
                    if exc.code not in ('api_http_error','task_timeout','provider_error','unsafe_resume',
                                        'request_budget','response_limit','response_format'):
                        raise
                    if exc.code=='api_http_error':
                        with self.management.connect() as db:
                            status=db.execute("""SELECT json_extract(value,'$.http_status') FROM objects
                                WHERE kind=? AND owner=? AND json_extract(value,'$.usage_id')=?""",
                                (self.source+'_receive',actor.employee_id,attempts[-1])).fetchone()
                        flags['denied']=bool(status and status[0] in (401,403,429))
                    flags['pending']+=1
                    return
                hit=self.cached(scope,key,720)
            else:
                flags['cached']+=1
            observed,raw=hit
            with self.management.connect() as db:
                ticket=db.execute("""SELECT json_extract(value,'$.usage_id') FROM objects
                    WHERE kind=? AND owner=? AND json_extract(value,'$.channel')=?
                    AND json_extract(value,'$.body_sha256')=? AND json_extract(value,'$.http_status')=200
                    ORDER BY rowid DESC LIMIT 1""",(self.source+'_receive',actor.employee_id,key,sha256(raw).hexdigest())).fetchone()
            if not ticket:
                raise WorkerError('source_version_changed')
            try:
                return observed,parse(raw.decode('utf-8-sig'),self.endpoint(key))
            except ValueError:
                self.reject(scope,actor,run,ticket[0])
                flags['review']+=1
                return

        self.links={}
        for group in plan:
            queue=[group]
            ids=set()
            for key in queue:
                update('reading',len(rows)+len(ids))
                hit=get(key,directory)
                if not hit:
                    continue
                _,(pages,profiles)=hit
                stats[group]['pages']+=1
                for n,url in sorted(pages.items()):
                    tag=f'{group}_{n}'
                    if n>1 and tag not in self.links:
                        self.links[tag]=url
                        queue.append(tag)
                for number,url in profiles.items():
                    ids.add(number)
                    self.links.setdefault('profile_'+number,url)
                    if group not in details.setdefault(number,[]):
                        details[number].append(group)
            stats[group]['records']=len(ids)
        for number,categories in details.items():
            key='profile_'+number
            hit=get(key,profile)
            if hit:
                stamp,row=hit
                rows.append(dict(profile=number,categories=categories,observed=stamp,row=row,decision='excluded'))
        for r in local:
            for k in r['categories']:
                stats[k]['local']+=1
        live={r['profile'] for r in rows}
        rows.extend(r for r in local if r['profile'] not in live)
        rows.sort(key=lambda r:plan.index(r['categories'][0]))
        return rows,dict(flags,local=len(local),records=len(live),pages=sum(s['pages'] for s in stats.values()),
                         categories=stats,requests=len(attempts))


    def run(self,update,materials):
        with workspaces.file_lock(self.owner.directory/'dev-standing-review.lock'):
            scope,actor=self.authorize()
            self.check(scope)
            self.cleanup()
            run=str(uuid4())
            rows,stats=self.scan(scope,actor,run,update)
            update('matching',len(rows))
            self.check(scope)
            return self.admit(scope,actor,run,rows,stats,materials,update)

    def admit(self,scope,actor,run,rows,stats,materials,update,*,preview=False):
        from dev_vietnam import KIND
        from verdantrock_leads.lead_collection.vn_yellow import match,overlay
        from verdantrock_leads.lead_collection.contracts import stable_id
        stored=self.stored(actor)
        old=self.read()
        prior={r['enterprise_id']:r for r in materials.combined(materials.active(),False,
                materials.provincial.active(),include_held=True)}
        for eid,row in old.items():
            prior[eid]=overlay(prior.get(eid),row)
        index=prior.copy()
        changes={}
        dates={}
        credits={}
        duplicates=excluded=0
        for entry in rows:
            row=entry['row']
            duplicates+=len(entry['categories'])-1
            if not row:
                if entry['decision']=='excluded':
                    excluded+=1
                else:
                    stats['review']+=1
                continue
            eid=match(row,index.values())
            if eid=='review':
                stats['review']+=1
                continue
            if not eid:
                eid=row['enterprise_id']
                if eid in stored or eid in changes:
                    if not row.get('tax_id') or not index.get(eid,{}).get('tax_id'):
                        stats['review']+=1
                        continue
                    eid=stable_id('VN','tax',row['tax_id'])
                    if eid in stored or eid in changes:
                        stats['review']+=1
                        continue
            if eid in changes:
                duplicates+=1
            credits.setdefault(eid,entry['categories'][0])
            candidate=dict(row,enterprise_id=eid)
            changes[eid]=overlay(changes.get(eid),candidate)
            index[eid]=overlay(prior.get(eid),changes[eid])
            dates[eid]=min(dates.get(eid,entry['observed']),entry['observed'])
        added=enriched=existing=contacts=0
        refs={}
        for eid,row in changes.items():
            before=prior.get(eid)
            if eid not in stored:
                added+=1
                stats['categories'][credits[eid]]['added']+=1
            elif before and any(not before.get(k) and row.get(k) for k in ('tax_id','phone','email','website')):
                enriched+=1
                contacts+=int(any(not before.get(k) and row.get(k) for k in ('phone','email')))
            else:
                existing+=1
            observed=dates[eid]
            until=min(observed+timedelta(days=scope['retention_days']),datetime.fromisoformat(scope['valid_until']))
            if not observed<=self.worker.clock()<until:
                raise WorkerError('source_rights')
            previous=stored.get(eid,{}).get('yellow_ref')
            if eid in old:
                # Never discard an active profile or a known tax number during partial replay.
                if not set(old[eid]['profiles'])<=set(row['profiles']) or any(
                        old[eid].get(k) and not row.get(k) for k in ('phone','email','tax_id')):
                    continue
            raw=json.dumps(row,sort_keys=True).encode()
            digest=sha256(raw).hexdigest()
            if eid in old and previous['sha256']==digest and previous['until']==until.isoformat():
                continue
            if preview:
                refs[eid]=None
                continue
            file=self.store_blob(scope,eid,raw)
            os.utime(file,(observed.timestamp(),observed.timestamp()))
            proof=dict(grant=scope['revision'],file=file.stem,until=until.isoformat(),sha256=digest,run=run)
            refs[eid]=dict(stored.get(eid,{}),enterprise_id=eid,country_code='VN',yellow_ref=proof)
        stats.update(duplicates=duplicates,excluded=excluded,contacts=contacts)
        result=dict(id=run,added=added,enriched=enriched,existing=existing,writes=len(refs),targets=len(changes),
                    requests=stats['requests'],failures=stats['pending']+stats['review'],yellow=stats)
        if not refs or preview:
            return result
        self.check(scope)
        update('admitting',len(refs))
        def commit(db):
            with self.worker.store.connect() as con:
                self.worker._emergency_gate(con,self.source)
            for eid,ref in refs.items():
                if datetime.fromisoformat(ref['yellow_ref']['until'])<=self.worker.clock():
                    raise WorkerError('source_rights')
                record=db.execute('SELECT * FROM objects WHERE kind=? AND natural_key=?',(KIND,eid)).fetchone()
                if record:
                    if record['owner']!=actor.employee_id or json.loads(record['value'])!=stored.get(eid):
                        raise WorkerError('authorization_scope')
                    self.management._update(db,self.management._row(record),ref)
                elif eid not in stored:
                    self.management._insert(db,KIND,actor.employee_id,ref,eid)
                else:
                    raise WorkerError('source_version_changed')
            return result
        return self.command(scope,actor,run,self.source+'_formal_admit',dict(refs=refs),commit)
