"""Owner-bound manual Vietnam collection. No URLs accepted from the desktop."""
from datetime import datetime, timedelta, timezone
import os
import re
import json
from uuid import UUID, uuid4
from hashlib import sha256
from urllib.parse import urljoin, urlsplit, parse_qs
from html.parser import HTMLParser

from fastapi import Request, Body
import d4_workspaces as workspaces
import dev_vietnam_review as review
from dev_cidb import Certification, renewal_due
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.api.auth import ApiError
from verdantrock_leads.lead_collection.contracts import fingerprint, stable_id
from verdantrock_leads.lead_collection.router import CountrySourceRouter

KIND = 'formal_lead_admission_vn'
URLS = {
    'camau':'https://kinhtexaydung.gov.vn/wp-content/uploads/2026/01/CV_Cong-bo-gia-VLXD-thang-12.signed.signed.639036490705759837-da-gop-1.pdf',
    'ag_nov':'https://sxd.angiang.gov.vn/sites/default/files/2026/11/FileDinhKemBaiViet/phu-luc-cong-bo-gia-vlxd-t11-2026-2.pdf',
    'asem':'https://asemconnectvietnam.gov.vn/Business.aspx?ID1=1&ZID1=0&nhomnganh_id=104',
    'angiang':'https://sxd.angiang.gov.vn/sites/default/files/2026/12/FileDinhKemBaiViet/phu-luc-cong-bo-gia-vlxd-t12-2026.pdf',
    'institute':'https://kinhtexaydung.gov.vn/',
    'ag_index':'https://sxd.angiang.gov.vn/cong-bo-gia-vat-tu-xay-dung-tinh-an-giang-ttcb',
    'prices':'https://kinhtexaydung.gov.vn/chuyen-muc-thong-tin-cong-bo/gia-vat-lieu-thi-truong/',
}


class Links(HTMLParser):
    def __init__(self,raw,origin):
        super().__init__()
        self.urls=[]
        self.origin=origin
        self.feed(raw.decode('utf-8-sig',errors='replace'))

    def handle_starttag(self,tag,attrs):
        if tag not in ('a','embed','iframe','object'):
            return
        values=dict(attrs)
        link=values.get('href') or values.get('src') or values.get('data')
        if link:
            self.urls.append(urljoin(self.origin,link.strip()).split('#')[0])


def channel_of(url):
    """Closed routes only. Reconstruct category/pagination URLs from integer selectors."""
    u=urlsplit(url)
    if u.scheme!='https' or u.fragment or re.search(r'\\|\.\.|%2e|%2f|%5c',url,re.I):
        return
    if u.netloc=='asemconnectvietnam.gov.vn' and u.path.lower()=='/business.aspx':
        params={k.lower():v for k,v in parse_qs(u.query).items()}
        category=params.get('nhomnganh_id',[''])[0]
        page=params.get('pagenum',['1'])[0]
        if re.fullmatch(r'[1-9][0-9]{0,4}',category) and re.fullmatch(r'[1-9][0-9]{0,3}',page):
            if category=='104' and page=='1':
                return 'asem'
            return 'asem_'+category+'_'+page
    if u.netloc=='kinhtexaydung.gov.vn' and not u.query:
        if re.fullmatch(r'/thong-tin-cong-bo/[a-z0-9-]+/',u.path) and re.search('vlxd|gia-vat-lieu',u.path):
            return 'notice_'+sha256(url.encode()).hexdigest()[:24]
        if re.fullmatch(r'/wp-content/uploads/20\d\d/\d\d/[^/?#]+\.pdf',u.path,re.I):
            return 'pdf_'+sha256(url.encode()).hexdigest()[:24]


def discover(raw,origin):
    return {key:url for url in Links(raw,origin).urls if (key:=channel_of(url))}


def directory_url(channel):
    match=re.fullmatch(r'asem_([1-9][0-9]{0,4})_([1-9][0-9]{0,3})',channel)
    if not match:
        raise WorkerError('authorization_scope')
    group,page=match.groups()
    base='https://asemconnectvietnam.gov.vn/Business.aspx?'
    if page=='1':
        return base+f'nhomnganh_id={group}&ID1=1&ZID1=0'
    return (base+f'ZID1=0&ID1=1&pagenum={page}&Nhomnganh_id={group}&DropDownLstBo_ID=0'
            '&DropDown_TCT_ID=0&DropDownLHDN_ID=0&DropDownHHoi_ID=0&tinhtp=0&key=')


PRIORITY_GROUPS=('216','256','71','102','266','12','257','129','41','42','13','101','105')


def directory_pages(channel, links):
    """Use sections for discovery only. Follow pagination inside the current section."""
    group='104' if channel=='asem' else channel.split('_')[1]
    available=set(links)
    others=['asem_'+n+'_1' for n in PRIORITY_GROUPS if channel=='asem' and 'asem_'+n+'_1' in available]
    return others+sorted((v for v in available if v.startswith('asem_'+group+'_') and v!=channel),
                         key=lambda v:int(v.rsplit('_',1)[1]))


def pending_pages(read,links):
    """Recover the frontier from the last durable company directory pages."""
    queue=['asem']
    seen=set()
    pending=[]
    for key in queue:
        if key in seen:
            continue
        seen.add(key)
        body=read(key)
        if body is None:
            pending.append(key)
            continue
        queue.extend(directory_pages(key,links(key,body)))
    return pending


def endpoint(channel):
    if channel.startswith('asem_'):
        return directory_url(channel)
    if channel not in URLS:
        raise WorkerError('authorization_scope')
    return URLS[channel]


class Vietnam(Certification):
    connect_timeout = 55
    source = 'vn_materials'
    policy_reader = staticmethod(review.current)

    def endpoint(self,channel):
        if channel in self.found:
            return self.found[channel]
        return endpoint(channel)

    def links(self,key,raw):
        found=discover(raw,self.endpoint(key))
        for channel,url in found.items():
            if channel.startswith(('notice_','pdf_')):
                self.found[channel]=url
        return list(found)

    def __init__(self,owner,connection,verify):
        from dev_vn_yellow import YellowPages
        from dev_vn_provincial import Provincial
        super().__init__(owner,connection,verify)
        self.cache=owner.directory/'vn-materials-projections'
        self.found={}
        self.yellow=YellowPages(owner,connection,verify)
        self.provincial=Provincial(owner,connection,verify)

    def cleanup(self):
        super().cleanup()
        self.yellow.cleanup()
        self.provincial.cleanup()

    def active(self):
        try:
            self.authorize()
            return True
        except WorkerError as exc:
            if exc.code in ('authorization_missing','authorization_expired','authorization_revoked'):
                return False
            raise

    def combined(self,materials,yellow,provincial=False,*,include_held=False,only_ids=None):
        from verdantrock_leads.lead_collection.vn_yellow import overlay
        kwargs={} if only_ids is None else {'only_ids':only_ids}
        items={r['enterprise_id']:r for r in self.read(include_held=include_held,**kwargs)} if materials else {}
        for enabled,provider in ((yellow,self.yellow),(provincial,self.provincial)):
            if enabled:
                for key,row in provider.read().items():
                    if only_ids is not None and key not in only_ids:continue
                    items[key]=overlay(items.get(key),row)
        return list(items.values())

    def collect(self,update,source='all'):
        results=[]
        if source in ('all','materials') and self.active():
            results.append(self.run(update))
        for name,provider in (('provincial',self.provincial),('yellow',self.yellow)):
            if source in ('all',name) and provider.active():
                results.append(provider.run(update,self))
        if not results:
            raise WorkerError('authorization_missing')
        result=results[0].copy()
        for other in results[1:]:
            for field in ('added','enriched','existing','requests','failures','writes'):
                result[field]+=other[field]
            for key in ('provincial','yellow'):
                if key in other:
                    result[key]=other[key]
                    result[key+'_run']=other['id']
        return result

    def response_cap(self, channel):
        return (96 if self.endpoint(channel).lower().endswith('.pdf') else 8)*1024*1024

    def read(self,*,include_held=False,only_ids=None):
        scope,actor=self.authorize()
        now=self.worker.clock()
        with self.management.connect() as db:
            refs=[json.loads(r[0]) for r in db.execute('SELECT value FROM objects WHERE kind=? AND owner=? ORDER BY rowid DESC',(KIND,actor.employee_id))]
        items=[]
        for ref in refs:
            if only_ids is not None and ref['enterprise_id'] not in only_ids:continue
            if (ref.get('held') and not include_held) or ref.get('grant')!=scope['revision'] or datetime.fromisoformat(ref['until'])<=now:
                continue
            raw=self.load_blob(scope,ref['enterprise_id'],ref['file'])
            if sha256(raw).hexdigest()!=ref['sha256']:
                raise WorkerError('source_version_changed')
            item=json.loads(raw)
            if item['country_code']!='VN' or item['enterprise_id']!=ref['enterprise_id']:
                raise WorkerError('authorization_scope')
            if all(item.get(k) for k in ('name','address','address_type','company_type','segments')) and (item['phone'] or item['email']):
                items.append(item)
        return items

    def run(self,update,*,cache_only=False):
        from verdantrock_leads.lead_collection.vietnam import parse_asem,parse_notice,merge,ancillary_only
        import pypdfium2
        with workspaces.file_lock(self.owner.directory/'dev-standing-review.lock'):
            scope,actor=self.authorize()
            self.check(scope)
            self.cleanup()
            plan=CountrySourceRouter.plan_vietnam(workspaces.ROOT/'config',country_code=scope['country'],provider=scope['provider'])
            run=str(uuid4())
            fetch,attempts=self.fetcher(scope,actor,run,update)
            prior={r['enterprise_id']:r for r in self.read()}
            def retained(key):
                hit=self.cached(scope,key,720)
                return hit[1] if hit else None
            pending=pending_pages(retained,self.links)
            queue=list(plan)
            for link in (
                '2026/12/CBGVLXD-An-Giang-T12-2026.pdf',
                '2026/09/CBGVLXD-T7-2026.pdf',
                '2025/12/Cong-bo-gia-VLXD-Can-Tho-T10-2025.pdf',
                '2025/06/TBVLXD_THANG-11_2024.pdf',
            ):
                url='https://kinhtexaydung.gov.vn/wp-content/uploads/'+link
                key=channel_of(url)
                self.found[key]=url
                if link.startswith('2026/12') and self.cached(scope,key,720):
                    # The Institute mirror already supplies this bulletin.
                    queue=[x for x in queue if x not in ('angiang','ag_index')]
                if self.cached(scope,key,720) or link.startswith(('2026/12','2026/09')):
                    queue.append(key)
            for slug in ('lam-dong-thang-09-2026','tinh-lao-cai-thang-10-2026','ca-mau-thang-10-2026'):
                url='https://kinhtexaydung.gov.vn/thong-tin-cong-bo/cong-bo-gia-vlxd-'+slug+'/'
                key=channel_of(url)
                self.found[key]=url
                queue.append(key)
            seen=set()
            found=[]
            sources={}
            attributed=set()
            observations={}
            failed={}
            deadline=datetime.fromisoformat(scope['valid_until'])
            with self.worker.store.connect() as db:
                recent={r[0] for r in db.execute("SELECT operation FROM provider_usage WHERE provider=? AND status!='ok' AND created_at>=?",
                         (self.source,(self.worker.clock()-timedelta(hours=24)).isoformat()))}
            downloaded=set()
            def retrieve(key):
                if key in failed:
                    return
                if key in recent:
                    failed[key]='previous_attempt'
                    return
                try:
                    fetch(key)
                    downloaded.add(key)
                except WorkerError as exc:
                    if exc.code not in ('api_http_error','provider_error','task_timeout','unsafe_resume','request_budget','response_format','response_limit'):
                        raise
                    failed[key]=exc.code
            if not cache_only:
                for key in pending:
                    retrieve(key)
            # Keep merge and attribution order independent of where the previous run stopped.
            while queue:
                key=queue.pop(0)
                if key in seen:
                    continue
                seen.add(key)
                update('reading',len(seen))
                hit=self.cached(scope,key,720)
                if cache_only and not hit:
                    failed[key]='not_cached'
                    continue
                if not cache_only and (not hit or renewal_due(hit[0],self.worker.clock(),deadline)):
                    retrieve(key)
                    hit=self.cached(scope,key,720)
                if not hit:
                    continue
                observed,raw=hit
                with self.management.connect() as db:
                    ticket=db.execute("SELECT json_extract(value,'$.usage_id') FROM objects WHERE kind='vn_materials_receive' AND owner=? "
                        "AND json_extract(value,'$.channel')=? AND json_extract(value,'$.body_sha256')=? AND json_extract(value,'$.http_status')=200 ORDER BY rowid DESC LIMIT 1",
                        (actor.employee_id,key,sha256(raw).hexdigest())).fetchone()
                if not ticket:
                    raise WorkerError('source_version_changed')
                url=self.endpoint(key)
                try:
                    if key.startswith('asem'):
                        queue.extend(v for v in directory_pages(key,self.links(key,raw)) if v not in seen and v not in queue)
                        rows,stats=parse_asem(raw,url)
                    elif url.lower().endswith('.pdf'):
                        if not raw.startswith(b'%PDF-'):
                            raise ValueError('not_pdf')
                        rows,stats=parse_notice(raw,url)
                        if stats.get('image_pages')==stats.get('pages'):
                            failed[key]='image_only'
                    else:
                        links=self.links(key,raw)
                        # A notice also links to unrelated archive posts. Follow its
                        # attachments only; discover notices from the official indexes.
                        targets=('pdf_',) if key.startswith('notice_') else ('notice_','pdf_')
                        queue.extend(v for v in links if v.startswith(targets) and v not in seen)
                        rows,stats=[],dict(links=len(links))
                except (ValueError,UnicodeError,pypdfium2.PdfiumError):
                    self.reject(scope,actor,run,ticket[0])
                    failed[key]='format'
                    continue
                identities={r['enterprise_id'] for r in rows}
                sources[key]=dict(stats,usage=ticket[0],eligible=len(rows),url=url,
                                  unique=len(identities),first_seen=len(identities-attributed-prior.keys()),
                                  repeated=len(identities & attributed))
                attributed.update(identities)
                observations[url]=observed
                found.extend(rows)
            update('matching',len(found))
            rows=merge(found)
            if not rows and failed:
                raise WorkerError('response_format')
            with self.management.connect() as db:
                stored={k:json.loads(v) for k,v in db.execute("SELECT natural_key,value FROM objects WHERE kind=? AND owner=?",(KIND,actor.employee_id))}
            added=enriched=existing=0
            refs={}
            yellow={r['enterprise_id']:r for r in self.combined(False,self.yellow.active(),self.provincial.active())}
            for row in rows:
                eid=row['enterprise_id']
                if yellow and eid not in prior:
                    from verdantrock_leads.lead_collection.vn_provincial_match import match
                    linked=match(row,yellow.values())
                    if linked=='review' or (eid in yellow and linked!=eid):
                        continue
                    if linked:
                        eid=linked
                        row=dict(row,enterprise_id=eid)
                old=prior.get(eid)
                if eid not in stored:
                    added+=1
                elif old and any(not old[k] and row[k] for k in ('phone','email')):
                    enriched+=1
                else:
                    existing+=1
                observed=min(observations[u.split('#')[0]] for u in row['sources'])
                until=min(deadline,observed+timedelta(days=scope['retention_days']))
                if until<=self.worker.clock():
                    raise WorkerError('source_rights')
                if old and any(old[k] and not row[k] for k in ('phone','email')):
                    continue
                data=json.dumps(row,sort_keys=True).encode()
                digest=sha256(data).hexdigest()
                if old and stored[eid]['sha256']==digest and stored[eid]['until']==until.isoformat():
                    continue
                file=self.store_blob(scope,eid,data)
                os.utime(file,(observed.timestamp(),observed.timestamp()))
                refs[eid]=dict(enterprise_id=eid,country_code='VN',grant=scope['revision'],file=file.stem,sha256=digest,
                               until=until.isoformat(),provider=self.source,run=run)
                if stored.get(eid,{}).get('yellow_ref'):
                    refs[eid]['yellow_ref']=stored[eid]['yellow_ref']
                if stored.get(eid,{}).get('provincial_ref'):
                    refs[eid]['provincial_ref']=stored[eid]['provincial_ref']
            # Only hold unsupported equipment/packaging/maintenance claims after
            # every contributing directory page has been successfully reread.
            held=0
            retained_ids={r['enterprise_id'] for r in rows}
            for eid,old in prior.items():
                if eid in retained_ids or not ancillary_only(old['product']):
                    continue
                if old['sources'] and all('#Biz_id=' in u and u.split('#')[0] in observations for u in old['sources']):
                    refs[eid]=dict(stored[eid],held='ancillary_only',review_run=run)
                    held+=1
            result=dict(id=run,added=added,existing=existing,enriched=enriched,requests=len(attempts),failures=len(failed),held=held,
                        directory_pages=sum(k.startswith('asem') for k in sources),
                        cached_pages=sum(k.startswith('asem') and k not in downloaded for k in sources),
                        pending_pages=sum(k.startswith('asem') for k in failed),resumed=len(pending),
                        notices=sum('pages' in v for v in sources.values()),
                        sources=sources,unavailable=failed,targets=len(rows),writes=len(refs))
            self.check(scope)
            update('admitting',len(refs))
            if not refs:
                return result
            def commit(db):
                with self.worker.store.connect() as con:
                    self.worker._emergency_gate(con,self.source)
                for eid,ref in refs.items():
                    if datetime.fromisoformat(ref['until'])<=self.worker.clock():
                        raise WorkerError('authorization_expired')
                    record=db.execute('SELECT * FROM objects WHERE kind=? AND natural_key=?',(KIND,eid)).fetchone()
                    if record:
                        if record['owner']!=actor.employee_id or json.loads(record['value'])!=stored.get(eid):
                            raise WorkerError('authorization_scope')
                        self.management._update(db,self.management._row(record),ref)
                    else:
                        self.management._insert(db,KIND,actor.employee_id,ref,eid)
                return result
            return self.command(scope,actor,run,'vn_materials_formal_admit',dict(refs=refs),commit)


def install(app,directory,task,authorize,respond):
    @app.get('/v1/vietnam')
    def state(request:Request):
        authorize(request)
        try:
            materials=directory.active()
            yellow=directory.yellow.active()
            provincial=directory.provincial.active()
            archive=getattr(app.state,'business_directory',None)
            items=(app.state.browse('vn')['items'] if hasattr(app.state,'browse')
                   else archive.rows('vn') if archive else directory.combined(materials,yellow,provincial))
            return respond(dict(task=task.status(),items=items,
                                authorized=materials or yellow or provincial or bool(items),materials=materials,yellow=yellow,provincial=provincial))
        except WorkerError as exc:
            if exc.code not in ('authorization_missing','authorization_expired','authorization_revoked'):
                raise
            return respond(dict(task=task.status(),items=[],authorized=False))

    @app.post('/v1/vietnam')
    def collect(request:Request,body:dict=Body(default={})):
        authorize(request)
        key=request.headers.get('idempotency-key','')
        try:
            source=body.get('source','all')
            if set(body)-{'source'} or source not in ('all','materials','yellow','provincial') or str(UUID(key))!=key:
                raise ValueError()
            if source=='yellow':
                directory.yellow.authorize()
            elif source=='provincial':
                directory.provincial.authorize()
            elif source=='materials' or not (directory.yellow.active() or directory.provincial.active()):
                directory.authorize()
        except WorkerError as exc:
            raise ApiError(exc.code,403) from None
        except ValueError:
            raise ApiError('invalid_input',422) from None
        return respond(task.start(key,runner=lambda update:directory.collect(update,source),source='vn' if source=='all' else source))
