"""Local geography service, independent of lead admission, CRM and provider dispatch."""
from contextlib import closing, ExitStack
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
import re
import sqlite3
import unicodedata
from threading import RLock
from uuid import UUID,uuid4

from fastapi import Body, Depends, Query, Request

import d4_workspaces as workspaces
import dev_map_review as review
from dev_cidb import Certification
from dev_map_index import REV,normalize
from dev_map_places import COUNTRIES, file_for, VERSION
from dev_map_context import Areas
from dev_map_layers import layer, bounds, open_geo, PACK
from dev_road_index import VERSION as ROAD_VERSION, index_path
from dev_map_landmarks import VERSION as LANDMARK_VERSION,open_bound
from dev_map_refine import REVISION as REFINEMENT,refine,compatible_address
from dev_road_matching import level, match_segment, better_point
from dev_driving import LocalDriver,graph
from dev_map_match import address_key, inside, EXTENTS, ADDRESS_TYPES, match_address, local_refs, recover_destination
from verdantrock_leads.api.auth import ApiError
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.lead_collection.errors import LeadError
from verdantrock_leads.lead_collection.contracts import fingerprint,stable_id
from verdantrock_leads.lead_collection.target_markets import segments

MANUAL='map_location_v1'
MATCHER='osm-address-3'
SG_LABELS={'registered_address':'注册地址','office_address':'办公地址',
           'production_facility':'工厂地址','operating_place':'经营地址'}


def regional_row(code,row):
    values=[row.get('phone'),*(row.get('phones') or []),row.get('email')]
    supplemental={}
    if code=='my':
        if compatible_address(row['address'],row.get('_address_context')):
            supplemental['_address_context']=row['_address_context']
        site=row.get('_official_site')
        if site and normalize(site[0])==normalize(row['name']) and normalize(site[1])!=normalize(row['address']):
            supplemental['_other_site']=site[1:]
    return dict(country=code,id=code+':'+row['enterprise_id'],enterprise_id=row['enterprise_id'],
        address=row['address'],addressLabel=row['address_type'],name=row['name'],industry=row['company_type'],
        contact=' · '.join(dict.fromkeys(v for v in values if v)),province=row.get('province',''),
        city=row.get('city',''),cities=row.get('cities',[]),segments=row.get('segments') or [],
        sites=row.get('sites') or [],stage='',freshness=row.get('freshness'),**supplemental)


def sg_row(row):
    fields={}
    for item in row['profile_fields']:
        if item.get('value') and item.get('evidence_id') and item.get('destination_review_id'):
            fields.setdefault(item['field'],item)
    addr=fields['address']
    industry=fields['company_type']['value']
    return dict(country='sg',id=row['id'],enterprise_id=row['enterprise_id'],name=row['name'],
        address=addr['value'],addressLabel=SG_LABELS[addr['address_type']],industry=industry,
        contact=fields['business_contact']['value'],province='',city='新加坡',cities=['新加坡'],
        segments=list(segments(industry)),sites=[],freshness=row.get('freshness'),stage=row.get('follow_up_stage') or 'new')


def locate(row,cache,version,search,*,retry=False):
    result=[]
    purpose=ADDRESS_TYPES.get(row['addressLabel'],'contact')
    for address in dict.fromkeys([row['address'],*row.get('sites',[])]):
        if not address or not address.strip():continue
        key=fingerprint([row['id'],row['name'],row['country'],row.get('city'),address,version])
        if key not in cache or (retry and not cache[key]):
            cache[key]=search(row,address)
        if cache[key]:
            role=purpose if address==row['address'] else 'listed'
            if cache[key].get('precision')=='company_place':role='approximate'
            result.append(dict(cache[key],address=address,purpose=role))
    return result


def correction(row,data):
    if (data.get('confirmed') is not True or data.get('crs')!='WGS84'
            or data.get('purpose') not in ('factory_verified','business','registered','office','contact','entrance','approximate')):
        raise ValueError('confirmation')
    x,y=data.get('lon'),data.get('lat')
    if any(type(n) not in (float,int) or not math.isfinite(n) for n in [x,y]):
        raise ValueError('position')
    if not inside(EXTENTS[row['country'].upper()],x,y):
        raise ValueError('country')
    address=data.get('address')
    if not isinstance(address,str) or not 4<=len(address.strip())<=450 or any(ord(c)<32 for c in address):
        raise ValueError('site')
    if data['purpose']=='factory_verified' and data.get('factory_evidence') is not True:
        raise ValueError('factory')
    return dict(lon=round(x,7),lat=round(y,7),purpose=data['purpose'],address=address.strip(),crs='WGS84',
                precision='manual_approximate' if data['purpose']=='approximate' else 'manual',
                source='负责人手工标注',verified=data['purpose']!='approximate')


def manual_identity(row):
    return fingerprint(['map-correction-v2',row['country'],row['id']])


def spelling(address):
    # Preserve punctuation distinguishing lots, units and numbered branches.
    return ' '.join(unicodedata.normalize('NFKC',address).casefold().split())


def binding(row):
    return fingerprint(spelling(row['address']))


def applicable(sites,row,entry):
    """Retain confirmations across metadata edits, never pin the new primary to the old one."""
    active={spelling(address):address for address in [*row.get('sites',[]),row['address']]}
    unchanged=entry.get('basis',binding(row))==binding(row)
    previous=set(entry.get('listed',[]))
    valid=[]
    for site in sites:
        key=spelling(site['address'])
        if key in active:
            valid.append(dict(site,address=active[key]))
        elif unchanged and fingerprint(key) not in previous:
            valid.append(site)
    return valid


def merge_manual(auto,manual):
    # A directory can repeat one numbered street address under two township
    # names. Only collapse matching automatic references within this identity.
    # Keep every source spelling in row.sites and every explicit manual site.
    sites={}
    numbered=set()
    for point in auto:
        street=point.get('matched','')
        address=point['address']
        if street and point.get('precision')=='street' and point.get('source_id'):
            suffix=address.rpartition(street)[2].strip()
            if street in address and re.fullmatch(r'[0-9]+号',suffix):
                key=(point['source_id'],street,suffix,point['lon'],point['lat'])
                if point['purpose']=='listed' and key in numbered:continue
                numbered.add(key)
        sites[address]=point
    for point in manual:sites[point['address']]=point
    return list(sites.values())


class EnterpriseMap(Certification):
    source=review.SOURCE
    policy_reader=staticmethod(review.current)

    selected=None

    def __init__(self,owner,connection,verify,formal,regional,*,selected=None):
        super().__init__(owner,connection,verify)
        self.formal,self.regional=formal,regional
        self.selected=selected
        self.cache=owner.directory/'enterprise-map-points'
        self.lock=RLock()
        self.epoch=None
        self.contexts={}
        self.driver=LocalDriver()
        from dev_map_online import OnlineMap
        self.online=OnlineMap(self)

    def root(self,scope):
        return workspaces.safe_path(self.owner.directory/'geography'/str(UUID(scope['revision'])))

    def rows(self,actor):
        rows=[]
        if 'SG' in actor.countries:
            offset=0
            while True:
                page=self.formal.business_page(actor,map_search=True,offset=offset,limit=100)
                rows.extend(sg_row(r) for r in page['items'] if r['state'] in ('prospect','converted'))
                following=page['next_offset']
                if following is None:
                    if page['partial'] or len(rows)!=page['total']:
                        raise ApiError('formal_directory_unavailable',503)
                    break
                if following<=offset:raise ApiError('formal_directory_unavailable',503)
                offset=following
        for cc,items in self.regional().items():
            rows.extend(regional_row(cc,item) for item in items)
        if len(rows)!=len({r['id'] for r in rows}) or any(not all(
                r[k] for k in ('address','addressLabel','industry','name','contact')) for r in rows):
            raise ApiError('directory_unavailable',503)
        return rows

    def _stored(self,scope,actor):
        with self.management.connect() as db:
            return {k:json.loads(value) for k,value in db.execute(
                'SELECT natural_key,value FROM objects WHERE kind=? AND owner=?',(MANUAL,actor.employee_id))
                if json.loads(value).get('grant')==scope['revision']}

    def _read_site(self,scope,key,entry):
        raw=self.load_blob(scope,key,entry['file'])
        if sha256(raw).hexdigest()!=entry['digest']:
            raise WorkerError('source_version_changed')
        return json.loads(raw)

    def destination_row(self,identity):
        return self.destination_rows([identity]).get(identity)

    def destination_rows(self,identities):
        """One fresh authorized projection per market and request. No cross-request row cache."""
        selected={}
        for identity in identities:
            if not isinstance(identity,str):continue
            region,sep,key=identity.partition(':')
            if not sep:region,key='sg',identity
            elif region not in ('cn','vn','my'):continue
            try:
                if str(UUID(key))!=key:continue
            except ValueError:
                continue
            selected.setdefault(region,set()).add(key)
        if not selected:return {}
        with self.lock:
            scope,actor=self.authorize()
            rows=[]
            for region,keys in selected.items():
                if region=='sg':
                    if 'SG' not in actor.countries:continue
                    # SG selections use formal lead IDs, not enterprise IDs.
                    page=self.formal.business_page(actor,map_search=False,ids=sorted(keys),offset=0,limit=len(keys))
                    rows.extend(sg_row(r) for r in page['items'] if r['id'] in keys and
                                r['state'] in ('prospect','converted'))
                else:
                    # Local regional directories validate their own current grants.
                    # The formal SG profile's countries do not describe these grants.
                    available=self.selected(region,keys) if self.selected else self.regional(region)
                    items=available.get(region,[])
                    rows.extend(regional_row(region,r) for r in items if r['enterprise_id'] in keys)
            if len({row['id'] for row in rows})!=len(rows):raise ApiError('directory_unavailable',503)
            rows=[r for r in rows if all(r[k] for k in ('address','addressLabel','industry','name','contact'))]
            if not rows:return {}
            return {r['id']:r for r in self._reconcile(scope,actor,rows,single=True)['items']}

    def _reconcile(self,scope,actor,rows,retry=False,*,single=False):
        root=self.root(scope)
        # Keep the r68 recovery version independent. The previous
        # reader prunes keys for any matcher it cannot identify.
        legacy_key=stable_id('map-auto',scope['revision'])
        storage_key=stable_id('map-auto-refined-v1',scope['revision'])
        cache_path=self.path(storage_key)
        previous={}
        if cache_path.is_file():
            previous=json.loads(self.load_blob(scope,storage_key,storage_key))
        elif self.path(legacy_key).is_file():
            previous=json.loads(self.load_blob(scope,legacy_key,legacy_key))
        cache=dict(previous)
        legacy_cache=None
        used=set()
        manual=self._stored(scope,actor)
        indices={}
        versions={}
        areas={}
        revisions={}
        roads_by_pack={}
        landmarks={}
        frontage=None
        with ExitStack() as stack:
            countries={r['country'].upper() for r in rows} if single else set(COUNTRIES)
            for pack in {PACK[cc] for cc in countries}:
                path=workspaces.safe_path(root/(pack+'-'+REV+'.sqlite3'))
                if not path.is_file():continue
                db=stack.enter_context(closing(open_geo(path)))
                rev,digest=db.execute('SELECT rev,digest FROM metadata').fetchone()
                if rev!=REV:continue
                indices[pack]=db
                versions[pack]=MATCHER+rev+digest
                extra=workspaces.safe_path(index_path(root,pack))
                if extra.is_file():
                    side=stack.enter_context(closing(open_geo(extra)))
                    if side.execute('SELECT * FROM metadata').fetchone()==(ROAD_VERSION,rev,digest):
                        roads_by_pack[pack]=side
                        anchors=open_bound(root,pack,digest)
                        if anchors is not None:
                            landmarks[pack]=stack.enter_context(closing(anchors))
                if pack=='guangdong' and pack in landmarks:
                    parcel_path=workspaces.safe_path(root/'guangdong-frontage1.sqlite3')
                    if parcel_path.is_file() and not parcel_path.is_symlink():
                        parcels=stack.enter_context(closing(open_geo(parcel_path)))
                        if parcels.execute('SELECT * FROM metadata').fetchone()==(LANDMARK_VERSION,rev,digest):
                            frontage=parcels
            for cc in COUNTRIES:
                if cc not in countries:continue
                # Bind each auxiliary index to the same original packs as the
                # installed map. A Guangdong update must not invalidate SG/VN.
                pack=PACK[cc]
                path=workspaces.safe_path(file_for(root,cc))
                labels=workspaces.safe_path(root/('names_'+cc+'-'+REV+'.sqlite3'))
                if pack not in indices or not path.is_file() or not labels.is_file():continue
                aux=stack.enter_context(closing(open_geo(path)))
                with closing(open_geo(labels)) as gazetteer:
                    name_rev,names=gazetteer.execute('SELECT rev,digest FROM metadata').fetchone()
                roads=indices[pack].execute('SELECT digest FROM metadata').fetchone()[0]
                if name_rev!=REV or aux.execute('SELECT * FROM metadata').fetchone()!=(VERSION,cc,roads,names):
                    continue
                areas[cc]=Areas(aux)
                if cc in ('CN','MY'):
                    revisions[cc]=versions[pack]+':context-1:'+VERSION+names
                elif cc in ('SG','VN'):
                    revisions[cc]=versions[pack]+':address-1:'+VERSION+names
            original=dict(revisions)
            for cc in areas:
                if PACK[cc] in roads_by_pack:revisions[cc]+=':'+ROAD_VERSION+':segment1'
            def references(cc):
                db=indices[PACK[cc]]
                context=(cc,revisions.get(cc,versions[PACK[cc]]))
                if context not in self.contexts:self.contexts[context]=local_refs(db,cc,root)
                return self.contexts[context]
            def original_search(r,address):
                cc=r['country'].upper()
                db=indices[PACK[cc]]
                refs=references(cc)
                previous_hit=match_address(db,cc,address,r['city'],refs=refs,name=r['name'],
                                           areas=areas.get(cc) if cc in ('CN','MY') else None)
                if not previous_hit and cc in ('SG','VN'):
                    previous_hit=recover_destination(db,cc,address,areas.get(cc),refs)
                side=roads_by_pack.get(PACK[cc])
                if not side or cc not in areas:return previous_hit
                if previous_hit and (previous_hit['precision'] not in ('place','locality','postal') or
                        level(db,areas[cc],r,dict(previous_hit,address=address))):return previous_hit
                near=match_segment(db,side,areas[cc],refs,r,address,previous_hit)
                best=better_point(previous_hit,near)
                if best and near and best is near and previous_hit:
                    best['supporting_feature']=previous_hit.get('source_id')
                    best['supporting_name']=previous_hit.get('matched')
                return best
            def search(r,address):
                nonlocal legacy_cache
                cc=r['country'].upper()
                pack=PACK[cc]
                if pack not in landmarks or cc not in areas:return original_search(r,address)
                # Preserve the previous decision for an unchanged address. A
                # failed or absent refinement must never erase existing evidence.
                identity=[r['id'],r['name'],r['country'],r['city'],address]
                legacy=fingerprint([*identity,revisions[cc]])
                if legacy not in previous and legacy_cache is None and not retry:
                    legacy_cache=(json.loads(self.load_blob(scope,legacy_key,legacy_key))
                                  if self.path(legacy_key).is_file() else {})
                if legacy in previous and not retry:prior=previous[legacy]
                elif legacy_cache and legacy in legacy_cache and not retry:prior=legacy_cache[legacy]
                else:prior=original_search(r,address)
                grade=level(indices[pack],areas[cc],r,dict(prior,address=address)) if prior else None
                if grade and not (grade=='road' and prior.get('span_m',0)>3000):return prior
                hit,_=refine(indices[pack],landmarks[pack],areas[cc],references(cc),r,address,prior,frontage)
                if not hit or not level(indices[pack],areas[cc],r,dict(hit,address=address),frontage):return prior
                return hit
            for row in rows:
                key=address_key(row)
                row['address_key']=key
                pack=PACK[row['country'].upper()]
                auto=[]
                other=row.pop('_other_site',None)
                if pack in indices:
                    cc=row['country'].upper()
                    version=revisions.get(cc,versions[pack])
                    if pack in landmarks and cc in areas:
                        version+=':'+LANDMARK_VERSION+':'+REFINEMENT
                        if cc=='CN' and frontage is not None:version+=':frontage1'
                        if row.get('_address_context'):version+=':'+fingerprint(row['_address_context'])
                    elif cc in original and original[cc]!=version:
                        # Reuse existing positive road/building/house evidence.
                        # The new index revisits only weaker or unmatched records.
                        for address in [row['address'],*row['sites']]:
                            prefix=[row['id'],row['name'],row['country'],row['city'],address]
                            prior=previous.get(fingerprint([*prefix,original[cc]]))
                            if prior and level(indices[pack],areas[cc],row,dict(prior,address=address)):
                                cache.setdefault(fingerprint([*prefix,version]),prior)
                    auto=locate(row,cache,version,search,retry=retry is True or retry==row['id'])
                    for address in [row['address'],*row['sites']]:
                        used.add(fingerprint([row['id'],row['name'],row['country'],row['city'],address,version]))
                    # Only the approved matching company's current website can
                    # contribute a separate site. Keep its own address and role.
                    if other and not any(level(indices[pack],areas.get(cc),row,p,frontage) for p in auto):
                        extra,label=other
                        alternate=dict(row,address=extra,addressLabel=label,sites=[])
                        alternate.pop('_address_context',None)
                        site_version=version+':web:'+label
                        used.add(fingerprint([row['id'],row['name'],row['country'],row['city'],extra,site_version]))
                        for site in locate(alternate,cache,site_version,search,retry=bool(retry)):
                            if level(indices[pack],areas.get(cc),row,site,frontage):
                                auto.append(dict(site,evidence='official_site',source=site['source']+' · 企业官网地址'))
                row.pop('_address_context',None)
                subject=manual_identity(row)
                # The previous release used the exact address-set digest.
                stored_key=subject if subject in manual else key
                entry=manual.get(stored_key)
                marked=applicable(self._read_site(scope,stored_key,entry),row,entry) if entry else []
                row['revision']=entry['revision'] if entry else 0
                row['locations']=merge_manual(auto,marked)
                for site in row['locations']:
                    grade=level(indices.get(pack),areas.get(row['country'].upper()),row,site,frontage)
                    site['road_level']=grade
                    if grade:
                        site['route_key']=fingerprint([row['id'],key,row['revision'],site])
        # An unavailable directory is not an instruction to discard previously located points.
        current=cache if getattr(self,'local_layers',False) else {k:v for k,v in cache.items() if k in used}
        if self.authorize()[0]!=scope:raise WorkerError('authorization_scope')
        # A one-row preview must neither prune the directory cache nor persist changes.
        if not single and (current!=previous or current and not cache_path.is_file()):
            file=self.store_blob(scope,storage_key,json.dumps(current,sort_keys=True).encode())
            os.replace(file,cache_path)
        return dict(items=rows,packs=list(versions),context_countries=sorted(areas),total=len(rows),crs='WGS84',
                    routing=[pack for pack in sorted(versions) if graph(root,pack)],
                    local_layers=getattr(self,'local_layers',False),valid_until=scope['valid_until'],new_matches=len(used-set(previous)))

    def snapshot(self,retry=False):
        with self.lock:
            scope,actor=self.authorize()
            def build():
                return self._reconcile(scope,actor,self.rows(actor),retry=retry)
            if hasattr(self,'display'):
                if retry:self.display.clear()
                else:return self.display.read('map',build)
            return build()

    def sync_if_changed(self):
        # Reuse the host maintenance loop; neither new nor changed rows cause external dispatch.
        with self.management.connect() as db:
            stamp=tuple(tuple(r) for r in db.execute("""SELECT kind,count(*),max(updated_at),sum(revision)
                FROM objects WHERE kind IN ('formal_lead_admission','formal_lead_admission_cn',
                'formal_lead_admission_vn','formal_lead_admission_my',?) GROUP BY kind ORDER BY kind""",(review.KIND,)))
        if stamp!=self.epoch and self.lock.acquire(blocking=False):
            try:
                directory_view(self)
                self.epoch=stamp
            finally:self.lock.release()

    def save(self,operation,data):
        with self.lock:
            scope,actor=self.authorize()
            row=next((r for r in self.rows(actor) if r['id']==data.get('id')),None)
            if row is None:raise ApiError('not_found',404)
            key=address_key(row)
            if data.get('address_key')!=key:raise ApiError('revision_conflict',409)
            site=correction(row,data)
            subject=manual_identity(row)
            revision=data.get('revision')
            if type(revision) is not int or revision<0:raise ValueError('revision')
            def commit(db):
                record=db.execute('SELECT * FROM objects WHERE kind=? AND natural_key=?',(MANUAL,subject)).fetchone()
                legacy=None if record else db.execute('SELECT * FROM objects WHERE kind=? AND natural_key=?',
                                                      (MANUAL,key)).fetchone()
                if legacy and legacy['owner']!=actor.employee_id:raise ApiError('scope_forbidden',403)
                if record and record['owner']!=actor.employee_id:raise ApiError('scope_forbidden',403)
                entry=json.loads((record or legacy)['value']) if record or legacy else {}
                prior=entry if entry.get('grant')==scope['revision'] else {}
                if revision!=prior.get('revision',0):raise ApiError('revision_conflict',409)
                existing=applicable(self._read_site(scope,subject if record else key,prior),row,prior) if prior else []
                original=data.get('original')
                if original and original!=site['address']:
                    if original not in {r['address'] for r in existing}:raise ValueError('original')
                    existing=[r for r in existing if r['address']!=original]
                updated=merge_manual(existing,[dict(site,checked_at=datetime.now(timezone.utc).isoformat())])
                if len(updated)>50:raise ValueError('sites')
                raw=json.dumps(updated,sort_keys=True).encode()
                blob=self.store_blob(scope,subject,raw)
                value=dict(grant=scope['revision'],revision=revision+1,digest=sha256(raw).hexdigest(),file=blob.stem,
                           basis=binding(row),listed=[fingerprint(spelling(v)) for v in row.get('sites',[])])
                if record:self.management._update(db,self.management._row(record),value)
                else:self.management._insert(db,MANUAL,actor.employee_id,value,subject)
                return dict(status='committed',operation_id=operation,revision=revision+1)
            return self.command(scope,actor,operation,'map_site_review',data,commit)


def directory_view(service):
    from dev_map_regions import regions
    from dev_map_provinces import provinces
    result=dict(service.snapshot())
    if result['items']:
        scope,_=service.authorize()
        markets={row['country'] for row in result['items']}
        result['regions']=regions(service.root(scope),markets)
        result['provinces']=provinces(service,scope,result['regions'])
        from dev_map_cities import cities
        result['cities']=cities(service.root(scope),scope)
    return result


def install(app,service,require,respond):
    def safe(fn):
        try:return respond(fn())
        except WorkerError as e:raise ApiError(e.code,403) from None
        except ValueError:raise ApiError('invalid_input',422) from None
        except (LeadError,sqlite3.Error,OSError,workspaces.WorkspaceError,KeyError):
            raise ApiError('map_unavailable',503) from None

    from dev_navigation import install as install_navigation
    install_navigation(app,service,require,safe)

    @app.get('/v1/enterprise-map')
    def directory(request:Request,principal=Depends(require('read'))):
        return safe(lambda:directory_view(service))

    @app.get('/v1/enterprise-map/notebook')
    def notebook(principal=Depends(require('read'))):
        from dev_map_book import read
        return safe(lambda:dict(read(service),network=service.online.available()))

    @app.get('/v1/enterprise-map/layer')
    def geographic_layer(request:Request,bbox:str=Query(max_length=100),zoom:int=Query(ge=2,le=20),
                         principal=Depends(require('read'))):
        def read():
            scope,_=service.authorize()
            return layer(service.root(scope),bounds(bbox),zoom)
        return safe(read)

    @app.get('/v1/enterprise-map/places')
    def visit_places(country:str=Query(pattern='^(cn|my|sg|vn|world)$'),q:str=Query(min_length=2,max_length=140),
                     principal=Depends(require('read'))):
        if country=='world':
            from dev_world_cities import search as cities
            return safe(lambda:cities(service,q))
        from dev_visit_search import search
        return safe(lambda:search(service,country,q))

    @app.post('/v1/enterprise-map/route')
    def car_route(request:Request,body:dict=Body(...),principal=Depends(require('read'))):
        def plan():
            if set(body)!={'start','end'}:raise ValueError('route')
            return service.driver.plan(service,body)
        return safe(plan)

    @app.post('/v1/enterprise-map')
    def edit(request:Request,body:dict=Body(...),principal=Depends(require('read'))):
        def submit():
            operation=request.headers.get('idempotency-key','')
            if str(UUID(operation))!=operation:raise ValueError('operation')
            if body.get('action') in ('global_open','global_tile','global_close','public_search','public_route'):
                return service.online.submit(operation,body)
            if body.get('action')=='notebook':
                from dev_map_book import save
                return save(service,operation,body)
            if body=={'action':'retry'}:
                snapshot=service.snapshot(retry=True)
                return dict(status='completed',operation_id=operation,total=snapshot['total'])
            fields={'action','id','address_key','original','revision','address','purpose','confirmed',
                    'factory_evidence','lon','lat','crs'}
            if body.get('action')!='save' or set(body)-fields:raise ValueError('command')
            return service.save(operation,body)
        return safe(submit)
