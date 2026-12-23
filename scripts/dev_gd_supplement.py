"""Supplemental six-city evidence. Same Worker, ledger, lock and retention as the parent."""
from datetime import datetime,timedelta
from hashlib import sha256
import json
import os
import re
from uuid import uuid4

from dev_cidb import Certification
from dev_china import China,CACHE_MARKER
import dev_gd_history_review as review
import dev_gd_review
from verdantrock_leads.lead_collection import gd_six as gd
from verdantrock_leads.lead_collection.contracts import stable_id
from verdantrock_leads.worker.contracts import WorkerError


class Supplement(Certification):
    source=gd.PROVIDER
    policy_reader=staticmethod(review.current)
    connect_timeout=12

    def __init__(self,owner,connection,verify):
        super().__init__(owner,connection,verify)
        self.cache=owner.directory/'cn-gd-six-projections'

    def check(self,scope):
        parent=dev_gd_review.current(self.owner,self.worker)
        if (parent['binding']!=scope['binding'] or scope['cities']!=parent['cities'] or
                any(scope[k]!=parent[k] for k in ('provider','daily','interval','retention_days','cost'))):
            raise WorkerError('authorization_scope')
        super().check(scope)

    def check_commit(self,db,parent,scope,actor):
        """Recheck both signed decisions on the writer's already-exclusive connection."""
        from types import SimpleNamespace
        from verdantrock_leads.worker.acra_standing import _latest
        for rules,issued in ((dev_gd_review,parent),(review,scope)):
            value,owner=_latest(db,SimpleNamespace(management=self.management),rules.KIND,rules.ACTION)
            if (owner!=actor.employee_id or value!=issued or
                    self.worker.clock()>=datetime.fromisoformat(issued['valid_until'])):
                raise WorkerError('authorization_scope')

    def endpoint(self,channel):
        from verdantrock_leads.lead_collection import gd_history as h
        if channel in h.AUTOMATIC:return h.PUBLICATIONS[channel][0]
        if channel in h.ONLINE_SITES:return h.WEB_SITES[channel][0]
        if channel not in review.HISTORY:
            raise WorkerError('authorization_scope')
        return review.HISTORY[channel]

    def response_cap(self,channel):
        return 10*1024*1024

    def once(self,scope,actor,run,update,channel):
        # Only a previously successful release can be read again after its retention period.
        with self.worker.store.connect() as db:
            row=db.execute("SELECT status,created_at FROM provider_usage WHERE provider=? AND operation=? ORDER BY id DESC LIMIT 1",
                           (self.source,channel)).fetchone()
        if row and (row[0]!='ok' or self.worker.clock()<datetime.fromisoformat(row[1])+timedelta(days=scope['retention_days'])):
            return None
        fetch,_=self.fetcher(scope,actor,run,update)
        return fetch(channel)

    def stage_reviewed(self,payload):
        """Local Owner only. A dated public index is not a live HTTP receipt."""
        import d4_workspaces as ws
        from datetime import timezone
        from verdantrock_leads.lead_collection import gd_history
        with ws.file_lock(self.owner.directory/'dev-standing-review.lock'):
            scope,actor=self.authorize()
            self.check(scope)
            stamp=datetime.strptime(payload['observed'],'%Y-%m-%d').replace(tzinfo=timezone.utc)
            if not stamp<=self.worker.clock()<stamp+timedelta(days=scope['retention_days']):
                raise WorkerError('source_rights')
            rows=gd_history.extract_pages(payload)
            if any(r['kind']=='directory' for r in rows):
                # A repeated snippet must not renew an existing observation, even
                # when another page on the same directory displays the same row.
                from dev_guangdong import Guangdong
                parent=Guangdong(self.owner,self.connection,self.verify)
                earlier=parent._indexed(*parent.authorize())
                def fact(r):
                    return (r['city'],gd._key(r['name']),gd._key(r.get('address')),
                            tuple(r.get('phones',[])),r.get('email'),r.get('uscc'),tuple(r.get('declared',[])))
                known={fact(r) for pages in (earlier,self.indexed(scope,actor)) for _,batch in pages.values()
                       for r in batch if r['kind']=='directory'}
                fresh=[]
                for row in rows:
                    if row['kind']=='directory':
                        key=fact(row)
                        if key in known:continue
                        known.add(key)
                    fresh.append(row)
                rows=fresh
            if not rows:return 0
            raw=json.dumps(rows,sort_keys=True).encode()
            digest=sha256(raw).hexdigest()
            key='supplement_'+digest[:24]
            if self.cached(scope,key,720):
                self.indexed(scope,actor)
                return 0
            self.audit(scope,actor,str(uuid4()),self.source+'_linked_local',
                       dict(grant=scope['revision'],body_sha256=digest,observed=stamp.isoformat(),
                            count=len(rows),pages=len(payload['pages']),
                            input_sha256=sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()))
            cache_id=stable_id('cidb-cache-v1',scope['revision'],key)
            file=self.store_blob(scope,cache_id,stamp.isoformat().encode()+b'\n'+raw)
            os.utime(file,(stamp.timestamp(),stamp.timestamp()))
            os.replace(file,self.path(cache_id))
            return len(rows)

    def indexed(self,scope,actor):
        from verdantrock_leads.lead_collection import gd_history
        with self.management.connect() as db:
            refs=[json.loads(r[0]) for r in db.execute(
                'SELECT value FROM objects WHERE kind=? AND owner=? ORDER BY rowid',
                (self.source+'_linked_local',actor.employee_id))]
        pages={}
        for ref in refs:
            if ref['grant']!=scope['revision']:continue
            digest=ref['body_sha256']
            hit=self.cached(scope,'supplement_'+digest[:24],720)
            if not hit:continue
            stamp,body=hit
            if sha256(body).hexdigest()!=digest or stamp.isoformat()!=ref['observed']:
                raise WorkerError('source_version_changed')
            for entry in json.loads(body):
                channel=gd_history.channel_for(entry['source'])
                if (channel!=entry['channel'] or not entry['indexed'] or
                    entry['observed']!=stamp.date().isoformat() or entry['city'] not in scope['cities']):
                    raise WorkerError('authorization_scope')
                if channel not in pages or pages[channel][0]<stamp:pages[channel]=(stamp,[])
                if pages[channel][0]!=stamp:continue
                if gd_history.detail_url(entry['source']):
                    # A company detail has only one subject. Retain its original
                    # audit and date, but apply the last reviewed field projection.
                    previous=pages[channel][1]
                    if previous and (previous[0]['city'],previous[0]['name'])!=(entry['city'],entry['name']):
                        raise WorkerError('source_version_changed')
                    pages[channel]=(stamp,[entry])
                elif entry not in pages[channel][1]:pages[channel][1].append(entry)
        return pages

    def checkpoint(self,scope,channel,raw):
        from verdantrock_leads.lead_collection import gd_history as h
        self.check(scope)
        _,actor=self.authorize()
        digest=sha256(raw).hexdigest()
        ticket=China._receipt(self,actor,channel,digest)
        item=dict(channel=channel,usage=ticket,sha256=digest)
        try:
            if channel in h.AUTOMATIC:
                item['lines']=h.project_office(channel,raw)
            else:
                item['rows']=[h.online_company(channel,raw)]
        except (ValueError,RuntimeError,KeyError,IndexError,UnicodeError,AssertionError) as exc:
            self.reject(scope,actor,str(uuid4()),ticket)
            raise WorkerError('response_format') from exc
        super().checkpoint(scope,channel,CACHE_MARKER+json.dumps(item,sort_keys=True).encode())

    def retained(self,parent,actor,run,update,*,preview):
        from verdantrock_leads.lead_collection import gd_history as h
        scope,person=self.authorize()
        self.check(scope)
        if actor.employee_id!=person.employee_id or scope['binding']!=parent['binding']:
            raise WorkerError('authorization_scope')
        records=[]
        stamps={}
        missing={}
        addresses={}
        seen=0
        attempts=0
        for key in (*h.AUTOMATIC,*h.ONLINE_SITES):
            hit=self.cached(scope,key,720)
            if not hit and not preview:
                try:
                    if self.once(scope,actor,run,update,key) is not None:
                        attempts+=1
                        hit=self.cached(scope,key,720)
                except WorkerError as exc:
                    if exc.code not in ('api_http_error','provider_error','task_timeout','unsafe_resume',
                                        'request_budget','response_limit','response_format'):raise
                    missing[key]=exc.code
                    if exc.code not in ('unsafe_resume','request_budget'):attempts+=1
            elif hit:seen+=1
            if not hit:continue
            stamp,body=hit
            if not body.startswith(CACHE_MARKER):raise WorkerError('source_version_changed')
            item=json.loads(body[len(CACHE_MARKER):])
            if item['channel']!=key or item['usage']!=China._receipt(self,actor,key,item['sha256']):
                raise WorkerError('source_version_changed')
            try:
                rowset=h.office_proofs(key,item['lines'],addresses) if key in h.AUTOMATIC else item['rows']
            except ValueError:
                missing[key]='response_format'
                continue
            if not rowset or any(r['source']!=self.endpoint(key) or r['city'] not in gd.CITIES for r in rowset):
                raise WorkerError('authorization_scope')
            stamps[key]=stamp
            records.extend(dict(r,observed=stamp.date().isoformat()) for r in rowset)
        online=len(stamps)
        actual={r['source'] for r in records}
        for key,(stamp,rows) in self.indexed(scope,actor).items():
            if rows[0]['source'] in actual:continue
            stamps[key]=stamp
            records.extend(rows)
        return records,stamps,dict(cached=seen,requests=attempts,unavailable=missing,online_pages=online)
