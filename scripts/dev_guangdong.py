"""Manual GD collection. Keep each observation under the grant that obtained it."""
from datetime import datetime,timedelta
from hashlib import sha256
import json
import os
from uuid import uuid4

import d4_workspaces as workspaces
from dev_china import China, CACHE_MARKER
import dev_gd_review as review
from dev_gd_supplement import Supplement
from verdantrock_leads.lead_collection import gd_history as history
from verdantrock_leads.lead_collection import gd_six as gd
from verdantrock_leads.lead_collection.contracts import stable_id
from verdantrock_leads.lead_collection.router import CountrySourceRouter
from verdantrock_leads.worker.contracts import WorkerError


def fetch_allowed(key,statuses,cached):
    if cached or statuses.get(key) in ('reserved','UNKNOWN','http_error','network_error','format_error','response_limit'):
        return False
    if key.split('_')[0] in gd.CITIES:
        return not any(v=='http_error' and k.split('_')[0] in gd.CITIES for k,v in statuses.items())
    return True


def indexed_pages(batches):
    """One source observation per URL. Later audited corrections replace the whole page."""
    result={}
    for stamp,rows in batches:
        pages={}
        for row in rows:
            channel=gd.projection_key(row['source'])
            if (channel!=row['channel'] or row['city']!=gd.index_city(row['source'])
                    or not row['indexed'] or stamp.date().isoformat()!=row['observed']):
                raise WorkerError('authorization_scope')
            pages.setdefault(channel,[]).append(row)
        for channel,entries in pages.items():
            if channel not in result or stamp>=result[channel][0]:
                result[channel]=(stamp,entries)
    return result


class Guangdong(China):
    source=gd.PROVIDER
    policy_reader=staticmethod(review.current)
    connect_timeout=12

    def __init__(self,owner,connection,verify):
        super().__init__(owner,connection,verify)
        self.cache=owner.directory/'cn-gd-six-projections'
        self.supplement=Supplement(owner,connection,verify)

    def extension(self):
        try:
            return self.supplement.authorize()[0]
        except WorkerError as exc:
            if exc.code in ('authorization_missing','authorization_expired','authorization_revoked','authorization_scope'):
                return None
            raise

    def scoped_rows(self,actor):
        stored=self.stored(actor)
        if not any(ref.get('supplement') for ref in stored.values()):return stored
        current=self.extension()
        result={}
        for key,ref in stored.items():
            if ref.get('supplement') and (not current or ref['supplement']!=current['revision']
                                          or datetime.fromisoformat(ref['until'])<=self.worker.clock()):
                # A revoked supplement cannot remove an independently usable original.
                if ref.get('held') or not ref.get('original'):continue
                ref=ref['original']
            result[key]=ref
        return result

    def endpoint(self,key):
        if key in gd.OFFICIAL:
            return gd.OFFICIAL[key][0]
        if key not in gd.SEEDS:
            raise WorkerError('authorization_scope')
        return gd.SEEDS[key]

    def plan(self,scope):
        if (scope['products']!=gd.SEEDS or scope['cities']!=gd.CITIES or scope['provider']!=self.source
                or not {'public_city_pages','linked_official_business_contact'}<=set(scope['linked'])):
            raise WorkerError('authorization_scope')
        base=CountrySourceRouter.plan_china(workspaces.ROOT/'config',country_code=scope['country'],
                                             provider=self.source)
        return (*base,*gd.OFFICIAL)

    @classmethod
    def receipt_kind(cls,pages):
        # Existing city-only readers must not try to interpret linked evidence.
        simple=all(page['url'].startswith('https://www.hunningtu.com/') for page in pages)
        return cls.source+('_local' if simple else '_linked_local')

    def stage_reviewed(self,payload):
        # Owner-only local operation, never an API body or an arbitrary file import.
        with workspaces.file_lock(self.owner.directory/'dev-standing-review.lock'):
            scope,actor=self.authorize()
            self.check(scope)
            self.plan(scope)
            observed,rows=gd.archived_rows(payload)
            if not observed<=self.worker.clock()<observed+timedelta(days=scope['retention_days']):
                raise WorkerError('source_rights')
            raw=json.dumps(rows,sort_keys=True).encode()
            digest=sha256(raw).hexdigest()
            key='public_index_'+digest[:24]
            stamp=observed.isoformat()
            if self.cached(scope,key,720):
                self._indexed(scope,actor)
                return len(rows)
            self.audit(scope,actor,str(uuid4()),self.receipt_kind(payload['pages']),dict(grant=scope['revision'],
                       body_sha256=digest,observed=stamp,count=len(rows),pages=len(payload['pages']),
                       input_sha256=sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()))
            cache_id=stable_id('cidb-cache-v1',scope['revision'],key)
            file=self.store_blob(scope,cache_id,stamp.encode()+b'\n'+raw)
            os.utime(file,(observed.timestamp(),observed.timestamp()))
            os.replace(file,self.path(cache_id))
            return len(rows)

    def _indexed(self,scope,actor):
        with self.management.connect() as db:
            refs=[json.loads(r[0]) for r in db.execute(
                'SELECT value FROM objects WHERE kind IN (?,?) AND owner=? ORDER BY rowid',
                (self.source+'_local',self.source+'_linked_local',actor.employee_id))]
        batches=[]
        for ref in refs:
            if ref['grant']!=scope['revision']:
                continue
            digest=ref['body_sha256']
            hit=self.cached(scope,'public_index_'+digest[:24],720)
            if not hit:
                continue
            stamp,body=hit
            if sha256(body).hexdigest()!=digest or stamp.isoformat()!=ref['observed']:
                raise WorkerError('source_version_changed')
            batches.append((stamp,json.loads(body)))
        return indexed_pages(batches)

    def source_ok(self,url,urls):
        if history.indexed_source(url):return True
        if url in urls or url==gd.CONTACT_PAGE or any(v[0]==url for v in gd.OFFICIAL.values()):
            return True
        try:
            gd.directory_city(url)
        except ValueError:
            return False
        return True

    def region(self,row):
        if (row.get('province')!='广东省' or row.get('city') not in gd.CITIES.values()
                or not set(row.get('cities',[]))<=set(gd.CITIES.values())):
            raise WorkerError('authorization_scope')
        # Show the existing first-party link in its own field, without counting a
        # display-only change as a new enrichment or rewriting an old lead.
        if not row.get('website'):
            website=next((v[0] for v in gd.OFFICIAL.values() if v[0] in row['sources']
                          and gd._key(v[2])==gd._key(row['name'])),None)
            if website:row=dict(row,website=website,field_sources=dict(row.get('field_sources',{}),website=website))
        return row

    def _project(self,scope,actor,key,raw,run):
        digest=sha256(raw).hexdigest()
        ticket=self._receipt(actor,key,digest)
        try:
            rows=gd.parse_public(key,raw)
        except ValueError as exc:
            if run:
                self.reject(scope,actor,run,ticket)
            raise WorkerError('response_format') from exc
        return CACHE_MARKER+json.dumps(dict(channel=key,sha256=digest,usage=ticket,rows=rows),
                                       sort_keys=True).encode()

    def run(self,update,*,preview=False,legacy=None):
        with workspaces.file_lock(self.owner.directory/'dev-standing-review.lock'):
            scope,actor=self.authorize()
            self.check(scope)
            plan=self.plan(scope)
            run=str(uuid4())
            if not preview:
                self.cleanup()
            fetch,attempts=self.fetcher(scope,actor,run,update)
            with self.worker.store.connect() as db:
                statuses=dict(db.execute('SELECT operation,status FROM provider_usage WHERE provider=? ORDER BY id',
                                         (self.source,)))
                pending={r[0] for r in db.execute("""SELECT operation FROM provider_usage
                    WHERE provider=? AND status IN ('reserved','UNKNOWN')""",(self.source,))}
                statuses.update(dict.fromkeys(pending,'UNKNOWN'))
            stamps={}
            unavailable={}
            records=[]
            cached=0
            pages={}
            for key in plan:
                update('reading',len(records))
                hit=self.cached(scope,key,720)
                try:
                    if hit:
                        cached+=1
                    elif preview or not fetch_allowed(key,statuses,False):
                        unavailable[key]=statuses.get(key,'not_cached')
                        continue
                    else:
                        fetch(key)
                        hit=self.cached(scope,key,720)
                        if not hit:
                            raise WorkerError('protected_database')
                    rows=self._read_source(scope,actor,key,hit,run,preview=preview)
                except WorkerError as exc:
                    if exc.code not in ('api_http_error','provider_error','task_timeout','unsafe_resume',
                                        'request_budget','response_limit','response_format'):
                        raise
                    statuses[key]='http_error' if exc.code=='api_http_error' else exc.code
                    unavailable[key]=exc.code
                    continue
                stamps[key]=hit[0]
                pages[key]=len(rows)
                records.extend(dict(row,observed=hit[0].date().isoformat()) for row in rows)
            indexed=self._indexed(scope,actor)
            live={r['source'] for r in records}
            for channel,(stamp,rows) in indexed.items():
                if rows[0]['source'] not in live:
                    stamps[channel]=stamp
                    records.extend(rows)
            update('matching',len(records))
            supplement=None
            granted=self.extension()
            supplemental={'requests':0,'online_pages':0,'cached':0}
            if granted:
                additional,times,supplemental=self.supplement.retained(scope,actor,run,update,preview=preview)
                records+=additional
                stamps.update(times)
                unavailable.update(supplemental['unavailable'])
                supplement=(granted,times)
            update('matching',len(records))
            rows,stats,_=history.reconcile(records,self.read())
            for city,city_stats in stats['cities'].items():
                local=[r for r in records if gd.CITIES[r['city']]==city]
                city_stats['online_pages']=len({r['source'] for r in local if not r.get('indexed')})
                city_stats['indexed_pages']=len({url for r in local if r.get('indexed')
                                                 for url in (r['source'],r.get('email_source'),r.get('business_source')) if url})
                city_stats['online_complete']=sum(city in r['cities'] and not any(
                    c.startswith(('index_','gd_index_')) for c in r['channels']) for r in rows)
            # Existing CN companies from suspended markets stay bound to their original grant.
            if legacy and legacy.active():
                from verdantrock_leads.lead_collection.cn_identity import match
                earlier=legacy.read()
                safe=[]
                for row in rows:
                    if match(row,earlier):
                        stats['review']+=1
                        stats['cities'][row['city']]['review']+=1
                    else:
                        safe.append(row)
                rows=safe
            indexed_total=len({url for r in records if r.get('indexed')
                               for url in (r['source'],r.get('email_source'),r.get('business_source')) if url})
            result=dict(stats,id=run,cached=cached+supplemental['cached']+indexed_total,requests=len(attempts)+supplemental['requests'],
                        failures=len(unavailable),unavailable=unavailable,targets=len(rows),
                        online_pages=len(pages)+supplemental['online_pages'],
                        indexed_pages=indexed_total)
            return self.admit(scope,actor,rows,stamps,result,update,preview=preview,supplement=supplement)


class Mainland:
    """One CN entry. The suspended product remains readable, never dispatched."""
    def __init__(self,owner,connection,verify):
        self.legacy=China(owner,connection,verify)
        self.six=Guangdong(owner,connection,verify)

    def can_collect(self):
        return self.six.active()

    def active(self):
        return self.six.active() or self.legacy.active()

    def authorize(self):
        return self.six.authorize()

    def read(self,*,only_ids=None):
        return [row for d in (self.legacy,self.six) if d.active()
                for row in (d.read() if only_ids is None else d.read(only_ids=only_ids))]

    def run(self,update):
        return self.six.run(update,legacy=self.legacy)

    def cleanup(self):
        self.legacy.cleanup()
        self.six.cleanup()
