"""Hash-bound, reviewed OSM input; deliberately contains no network client."""
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
from typing import Literal
import json,re
from pydantic import Field,model_validator
from shapely.geometry import box,Point

from ..b2b_sources.models import SafeModel,RightsGrant,Right
from ..multi_source.osm import adapt_osm,load_tags
from ..search_planning.catalog import load_area,load_catalog
from ..search_planning.geography import load_boundary
from .contracts import stable_id,fingerprint
from .provider_protocol import ProviderRecord,ProviderBatch,SourceRights

TAGS={'name','name:en','operator','industrial','man_made','product','shop','addr:housenumber','addr:street','addr:postcode','addr:city','addr:country'}
SG_REVIEW_TAGS=TAGS|{'landuse','office','craft','building','trade'}
CONTACT_KEYS = ('phone', 'contact:phone', 'email', 'contact:email')


def contact_tags(tags):
    """Only the dedicated regional contact projection may retain these additional tags."""
    return {key: value for key, value in tags.items()
            if key in SG_REVIEW_TAGS or key in CONTACT_KEYS or key.startswith('addr:')
            or key in {'contact:private', 'phone:private', 'email:private', 'ref:UEN', 'ref:uen'}}

FIELDS={'company_name','address','industry_category'}
ROOT=Path(__file__).resolve().parents[3]
SG_PBF_REVIEW='sg_osm_pbf_review'
SG_PBF_REVIEW_MAX_RECORDS=50
SG_PBF_REVIEW_DIRECTORY='osm-reviewed-packages'


def trial_scope(config_dir='config'):
    from .router import CountrySourceRouter
    router=CountrySourceRouter(config_dir,ROOT/'data/leads.sqlite3');r=router.config.regions['sg_west_tile8']
    area=load_catalog(config_dir).area(r.parent_area_id);boundary=load_boundary(area)
    w,s,e,n=r.bbox;cells=[]
    for y in range(4):
        for x in range(4):
            bbox=(w+(e-w)*x/4,s+(n-s)*y/4,w+(e-w)*(x+1)/4,s+(n-s)*(y+1)/4)
            if boundary.geometry.covers(box(*bbox)):cells.append(bbox)
    if not cells:raise ValueError('trusted_small_scope_missing')
    return dict(country_code='SG',region='sg_west_tile8',bbox=cells[0],geometry_verified=True,
        boundary_sha256=area.boundary.geometry_sha256,boundary_version=area.boundary.version,
        boundary_source=area.boundary.source_url,boundary_license=area.boundary.license,
        limitation='Cached administrative snapshot, not proof of industry, current facility or customer status')


def singapore_pbf_review_scope(config_dir='config'):
    area=load_area(config_dir,'5fc98424-0388-5a16-bba1-2b5dc04e5fb5')
    geometry=load_boundary(area).geometry
    return dict(country_code='SG',region=SG_PBF_REVIEW,bbox=geometry.bounds,
        boundary_sha256=area.boundary.geometry_sha256)


def trial_proposal(config_dir='config'):
    scope=trial_scope(config_dir);w,s,e,n=scope['bbox']
    mappings=load_tags()[:5]
    selectors=['nwr'+''.join('['+json.dumps(k)+'='+json.dumps(v)+']' for k,v in item['selector'].items())+f'({s},{w},{n},{e});' for item in mappings]
    query='[out:json][timeout:25][maxsize:16777216];('+''.join(selectors)+');out meta center 20;'
    return dict(status='READY_PENDING_EXTERNAL_APPROVAL',country_code='SG',scope=scope,
        endpoint='https://overpass-api.de/api/interpreter',method='POST',content_type='application/x-www-form-urlencoded',
        query=query,query_sha256=sha256(query.encode()).hexdigest(),maximum_requests=1,maximum_response_bytes=1048576,
        maximum_records=20,maximum_cost_usd='0',wall_timeout_seconds=35,automatic_retries=0,redirects=False,
        execution_window='One explicitly approved hour; no approval is currently installed',
        fields=sorted(TAGS),discarded_fields=['uid','user','changeset','phone','email','website','unrelated_tags'],
        retention='Projected independent ODbL package and review records: at most 30 days, subject to grant expiry; raw wire kept only in memory with SHA256 receipt',
        uses=['isolated_odbl_internal_review'],excluded_uses=['Sales','CRM_import','CSV_export','production_write','automatic_relationship_confirmation'],
        source_license='ODbL-1.0',license_url='https://www.openstreetmap.org/copyright',attribution='© OpenStreetMap contributors',
        stop_conditions=['one request completed or failed','timeout, redirect or HTTP failure','response above byte or record limit','partial response remark','country, schema, licence or object version mismatch'],
        coverage='Bounded representative sample, total and completeness unknown; node location / way or relation bbox centre is not proof of a factory',
        current_execution_enabled=False,new_collection_verified=False,ingested_count=None,duplicate_count=None,pending_review_count=None)


class OsmPackagePolicy(SafeModel):
    package_sha256:str=Field(pattern='^[a-f0-9]{64}$')
    source_kind:Literal['real_provider','synthetic_test']
    country_code:Literal['SG']
    region:Literal['sg_west_tile8','sg_osm_pbf_review']
    bbox:tuple[float,float,float,float]
    boundary_sha256:str=Field(pattern='^[a-f0-9]{64}$')
    review_reference:str=Field(min_length=20,max_length=1000)
    valid_from:datetime
    valid_until:datetime
    grant:RightsGrant
    api_review:Right='unknown'
    geometry:Right='unknown'
    association:Right='denied'
    business_evidence:Right=Field(default='denied',exclude_if=lambda value:value=='denied')

    @model_validator(mode='after')
    def bounded(self):
        business=(self.business_evidence=='permitted' and self.region==SG_PBF_REVIEW
            and self.source_kind=='real_provider' and self.association=='permitted' and self.api_review=='permitted')
        if self.business_evidence not in {'denied','permitted'} or (self.business_evidence=='permitted' and not business):
            raise ValueError('osm_business_evidence_scope_denied')
        if any(v.tzinfo is None for v in (self.valid_from,self.valid_until,self.grant.reviewed_at,self.grant.expires_at) if v is not None):
            raise ValueError('osm_timezone_required')
        if (self.valid_until<=self.valid_from or (self.valid_until-self.valid_from).total_seconds()>3600
            or self.grant.provider_id!='osm' or self.grant.dataset_id!=self.package_sha256
            or self.grant.product_id!=('osm_objects' if self.source_kind=='real_provider' else 'osm_test_protocol')
            or self.grant.license_url!='https://www.openstreetmap.org/copyright' or self.grant.countries!=['SG']
            or self.grant.identity_kinds!=['place'] or not set(self.grant.fields)<=FIELDS
            or self.grant.crm_storage!='denied' or self.grant.csv_export!='denied'
            or self.grant.b2b_prospecting!=('permitted' if business else 'denied')
            or self.grant.commercial_internal!='permitted' or self.grant.retention!='permitted'
            or self.grant.expires_at is None or (self.grant.expires_at-self.grant.reviewed_at).total_seconds()>31*86400):
            raise ValueError('osm_rights_or_scope_denied')
        return self


def checked_file(root,name,maximum):
    root=Path(root).resolve();path=root/name
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink!=1 or path.stat().st_size>maximum:raise ValueError('package_file_denied')
    return path.read_bytes()


def date(value):
    if not isinstance(value,str):raise ValueError('osm_version_time_required')
    v=datetime.fromisoformat(value.replace('Z','+00:00'))
    if v.tzinfo is None:raise ValueError('osm_timezone_required')
    return v


def project_wire(raw):
    """Pure projection before writing an approved real capture to disk.

    Discards mapper identity, contacts, URLs, changesets and unrelated tags.
    The caller retains only a hash of the original response, never its contents.
    """
    if len(raw)>1048576:raise ValueError('osm_byte_limit')
    data=json.loads(raw)
    if data.get('remark') or not isinstance(data.get('elements'),list) or len(data['elements'])>20:raise ValueError('osm_incomplete_or_record_limit')
    elements=[]
    for row in data['elements']:
        value={k:row[k] for k in ('type','id','version','timestamp','lat','lon','center') if k in row}
        if 'center' in value:value['center']={k:v for k,v in value['center'].items() if k in {'lat','lon'}}
        value['tags']={k:v for k,v in (row.get('tags') or {}).items() if k in TAGS}
        elements.append(value)
    projected=dict(osm3s={'timestamp_osm_base':data.get('osm3s',{}).get('timestamp_osm_base')},
        elements=elements,capture={'wire_sha256':sha256(raw).hexdigest(),'projection':'d10.osm.v1'})
    if 'synthetic' in data:
        if type(data['synthetic']) is not bool:raise ValueError('osm_synthetic_origin_mismatch')
        projected['synthetic']=data['synthetic']
    return json.dumps(projected,sort_keys=True,separators=(',',':')).encode()


class OsmPackage:
    def __init__(self,root,*,config_dir='config'):
        self.root=Path(root).resolve();self.config_dir=Path(config_dir)
        self.policy=OsmPackagePolicy.model_validate_json(checked_file(self.root,'osm-policy.json',65536))
        scope=(singapore_pbf_review_scope if self.policy.region==SG_PBF_REVIEW else trial_scope)(config_dir)
        if tuple(scope['bbox'])!=self.policy.bbox or scope['boundary_sha256']!=self.policy.boundary_sha256:raise ValueError('osm_country_scope_changed')
        self.policy_hash=fingerprint(self.policy.model_dump(mode='json'))
        area=load_catalog(self.config_dir).area('5fc98424-0388-5a16-bba1-2b5dc04e5fb5')
        self.boundary=load_boundary(area).geometry
        self.dependencies=[self.config_dir/name for name in ('global_catalog.yaml','lead_collection.yaml','providers.yaml','osm_tags.yaml')]+[Path(area.boundary.geometry_path)]
        pbf_policy=self.config_dir/'osm_singapore_pbf.yaml'
        if pbf_policy.is_file():self.dependencies.append(pbf_policy)
        self.dependency_hash=sha256(b''.join(path.read_bytes() for path in self.dependencies)).hexdigest()
        self.mappings=load_tags(self.config_dir/'osm_tags.yaml')

    def check(self,*,execution=True):
        if sha256(b''.join(path.read_bytes() for path in self.dependencies)).hexdigest()!=self.dependency_hash:raise ValueError('osm_country_configuration_changed')
        current=OsmPackagePolicy.model_validate_json(checked_file(self.root,'osm-policy.json',65536))
        if fingerprint(current.model_dump(mode='json'))!=self.policy_hash:raise ValueError('osm_rights_changed')
        now=datetime.now(timezone.utc);g=current.grant
        if g.reviewed_at>now or g.expires_at<=now:raise ValueError('osm_rights_expired')
        if execution and not current.valid_from<=now<current.valid_until:raise ValueError('osm_execution_expired')

    def batch(self,query=None):
        self.check();raw=checked_file(self.root,'osm-package.json',1048576)
        p=self.policy
        if sha256(raw).hexdigest()!=p.package_sha256:raise ValueError('osm_package_hash_changed')
        data=json.loads(raw);synthetic=p.source_kind=='synthetic_test'
        if bool(data.get('synthetic',False))!=synthetic:raise ValueError('osm_synthetic_origin_mismatch')
        sg_review=p.region==SG_PBF_REVIEW
        maximum=SG_PBF_REVIEW_MAX_RECORDS if sg_review else 20
        admissible_tags=SG_REVIEW_TAGS if sg_review else TAGS
        if data.get('remark') or not isinstance(data.get('elements'),list) or len(data['elements'])>maximum:raise ValueError('osm_incomplete_or_record_limit')
        base=date(data.get('osm3s',{}).get('timestamp_osm_base'))
        if base>datetime.now(timezone.utc):raise ValueError('osm_future_version')
        pbf=data.get('capture',{}).get('projection')=='d13.pbf.v1'
        if sg_review:
            from .osm_pbf import published_singapore_pbf
            if (not pbf or not published_singapore_pbf(data['capture'].get('source_url',''))
                    or 'selection' not in data['capture']):
                raise ValueError('sg_pbf_review_provenance_required')
        if pbf:
            from .osm_pbf import validate_pbf_evidence
            validate_pbf_evidence(data['capture'],base,config_dir=self.config_dir)
        elif not synthetic and (data.get('capture',{}).get('projection')!='d10.osm.v1' or not re.fullmatch('[a-f0-9]{64}',data.get('capture',{}).get('wire_sha256',''))):raise ValueError('osm_capture_evidence_required')
        boundary=self.boundary
        w,s,e,n=p.bbox;records=[];seen={};duplicates=0
        for raw_row in data['elements']:
            if not synthetic and (set(raw_row)-{'type','id','version','timestamp','lat','lon','center','tags'} or set(raw_row.get('tags',{}))-admissible_tags):raise ValueError('osm_unapproved_raw_field')
            row={k:v for k,v in raw_row.items() if k in {'type','id','version','timestamp','lat','lon','center'}}
            row['tags']={k:v for k,v in (raw_row.get('tags') or {}).items() if k in admissible_tags}
            if row['tags'].get('addr:country','SG').upper()!='SG':raise ValueError('osm_country_denied')
            if type(row.get('id')) is not int or row['id']<=0 or type(row.get('version')) is not int or row['version']<=0:raise ValueError('osm_object_version_required')
            observed=date(row.get('timestamp'))
            if observed>base:raise ValueError('osm_object_newer_than_snapshot')
            c=adapt_osm(row,'SG',p.region,self.mappings,sg_target_review=sg_review)
            if c.latitude is None or c.longitude is None or not (w<=c.longitude<=e and s<=c.latitude<=n) or not boundary.covers(Point(c.longitude,c.latitude)):raise ValueError('osm_country_scope_denied')
            if not c.taxonomy:raise ValueError('osm_industry_selector_mismatch')
            c.metadata.update(synthetic=synthetic,package_sha256=p.package_sha256,snapshot_base=base.isoformat(),source_kind=p.source_kind)
            if pbf:
                c.metadata.update(file_provenance=data['capture'],coordinate_kind='node' if row['type']=='node' else 'in_scope_geometry_representative_point')
            fields={}
            for key,value in [('company_name',c.company_name),('address',c.address),('industry_category',c.basic_category)]:
                if key in p.grant.fields and value:fields[key]=value
            # Only licensed fields remain in the stored native Candidate.
            if 'company_name' not in p.grant.fields:c.company_name=None
            if 'address' not in p.grant.fields:c.address=None
            if 'industry_category' not in p.grant.fields:c.basic_category=None;c.taxonomy=[]
            # Raw tags are evidence too: remove unlicensed values, including aliases.
            retained_tags={}
            for key,value in c.metadata['tags'].items():
                field='company_name' if key in {'name','name:en','operator'} else ('address' if key.startswith('addr:') else 'industry_category')
                if field in p.grant.fields:retained_tags[key]=value
            c.metadata['tags']=retained_tags
            c.metadata.pop('changeset',None)
            if p.geometry!='permitted':c.latitude=None;c.longitude=None
            prior=seen.get(c.source_record_id)
            identity=fingerprint(c.model_dump(mode='json'))
            if prior:
                if prior!=identity:raise ValueError('osm_duplicate_conflict')
                duplicates+=1;continue
            seen[c.source_record_id]=identity
            records.append(ProviderRecord(id=stable_id('osm-package-record',c.source_record_id,c.source_version,p.package_sha256),provider='osm',
                source_record_id=c.source_record_id,source_version=c.source_version,observed_at=base,country_code='SG',region=p.region,
                industry=c.basic_category or 'unknown',kind='map_place',fields=fields,geometry=None,source_url=c.source_url,
                rights=SourceRights(source_license='ODbL-1.0',license_url='https://www.openstreetmap.org/copyright',attribution='© OpenStreetMap contributors; ODbL 1.0',
                    storage_partition='odbl',scope='approved_odbl_package',**{k:getattr(p.grant,k) for k in ('commercial_internal','retention','crm_storage','csv_export','b2b_prospecting')}),
                synthetic=synthetic,grant=p.grant,retained_place=c,evidence_reference='osm-package:'+p.package_sha256,
                permitted_destinations=['odbl_review_only'],quality_flags=['facility_unconfirmed','sales_not_approved']))
        rejected=0
        if query is not None:
            if query.provider!='osm' or query.country_code!='SG' or query.region!=p.region:raise ValueError('osm_country_query_denied')
            qw,qs,qe,qn=query.bbox
            if not(qw<=w<e<=qe and qs<=s<n<=qn):raise ValueError('osm_query_scope_denied')
            selected=[]
            for row in records:
                text=' '.join(row.fields.values()).casefold()
                if (any(term.casefold() in text for g in query.queries for term in g.exclusions)
                    or not any(term.casefold() in text for g in query.queries for term in g.terms)):
                    rejected+=1
                else:selected.append(row)
            records=selected
        return ProviderBatch(query_id=query.query_id if query else stable_id('osm-package-query',p.package_sha256),provider='osm',fixture_id='osm-package:'+p.package_sha256,
            records=records,scanned=len(data['elements']),duplicates=duplicates,rejected=rejected,bytes_read=len(raw),strategy='approved_osm_package',synthetic=synthetic)

    def verify(self,batch,query=None):
        if fingerprint(batch.model_dump(mode='json'))!=fingerprint(self.batch(query).model_dump(mode='json')):raise ValueError('osm_package_content_mismatch')
