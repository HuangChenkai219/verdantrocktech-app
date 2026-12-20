"""Bounded local PBF processing, with OSM identity and independent ODbL storage.

Never downloads files. File provenance is operator-declared and hash checked,
not a claim that a filename proves its origin. Native parsing runs in a worker
with a wall-clock deadline and sampled RSS ceiling, including area pre-scan.
"""
from __future__ import annotations

from datetime import datetime
import hashlib
import importlib.util
import json
import multiprocessing
from pathlib import Path
import sqlite3
import time
from typing import Literal
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import BaseModel,ConfigDict,Field,model_validator
from shapely import wkt
from shapely.geometry import box,Point

from .osm import adapt_osm,load_tags,sg_target_categories
from .types import SearchBatch,SearchRequest,ProviderError


class LocalError(ProviderError,ValueError):
    """Controlled public code; retains ValueError compatibility for library callers."""


def checked_manifest(value) -> 'ExtractManifest':
    try:return ExtractManifest.model_validate(value)
    except ValueError:raise LocalError('local_manifest_invalid') from None


class ExtractManifest(BaseModel):
    model_config=ConfigDict(extra='forbid',hide_input_in_errors=True)
    source_url: str
    license: Literal['ODbL-1.0']
    attribution: str=Field(min_length=1,max_length=1000)
    downloaded_at: datetime
    data_version: str=Field(min_length=1,max_length=200)
    sha256: str=Field(pattern=r'^[0-9a-f]{64}$')
    country_codes: list[str]=Field(min_length=1,max_length=20)
    synthetic: bool=False

    @model_validator(mode='after')
    def valid_provenance(self):
        u=urlsplit(self.source_url)
        if u.scheme!='https' or not u.hostname or u.username or u.password or u.query or u.fragment:
            raise ValueError('Invalid extract source URL')
        if not self.downloaded_at.tzinfo:raise ValueError('Download date needs timezone')
        if any(len(x)!=2 or not x.isascii() or not x.isupper() or not x.isalpha() for x in self.country_codes):
            raise ValueError('Invalid country codes')
        return self


class LocalLimits(BaseModel):
    model_config=ConfigDict(extra='forbid',hide_input_in_errors=True)
    max_file_mb: float=Field(default=32,gt=0,le=32)
    max_scan_elements: int=Field(default=100000,ge=1,le=1000000)
    max_seconds: float=Field(default=30,gt=0,le=60)
    max_rss_mb: int=Field(default=256,ge=64,le=512)
    max_geometry_vertices: int=Field(default=10000,ge=4,le=10000)
    max_result_mb: int=Field(default=8,ge=1,le=8)


class SingaporePbfLimits(LocalLimits):
    """Resource profile for a verified BBBike Singapore extract only."""
    max_file_mb: float=Field(default=64,gt=0,le=64)
    max_scan_elements: int=Field(default=8000000,ge=1,le=8000000)
    max_seconds: float=Field(default=120,gt=0,le=120)


GEOFABRIK_SG = ('https://download.geofabrik.de/asia/malaysia-singapore-brunei/'
                'malaysia-singapore-brunei-261211.osm.pbf')


class RegionalContactLimits(LocalLimits):
    max_file_mb: float=Field(default=260000000/1048576,gt=0,le=260000000/1048576)
    max_scan_elements: int=Field(default=8000000,ge=1,le=8000000)
    max_seconds: float=Field(default=180,gt=0,le=180)
    max_rss_mb: int=Field(default=1536,ge=64,le=1536)


def require_singapore_extract(manifest):
    source = urlsplit(manifest.source_url)
    if (manifest.country_codes != ['SG'] or source.hostname not in {'download.bbbike.org','download2.bbbike.org'}
            or source.path != '/osm/bbbike/Singapore/Singapore.osm.pbf' or source.port not in {None,443}):
        raise LocalError('pbf_sg_provenance_required')


def _hash(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def preflight(path: Path,manifest: ExtractManifest | dict,limits: LocalLimits | None=None) -> dict:
    """Validate a small file and declaration without native parsing or networking."""
    manifest=checked_manifest(manifest);limits=limits or LocalLimits();path=Path(path)
    if not path.name.endswith('.osm.pbf') or not path.is_file():raise LocalError('local_pbf_invalid')
    size=path.stat().st_size
    if not 0<size<=limits.max_file_mb*1024*1024:raise LocalError('local_file_limit')
    if _hash(path)!=manifest.sha256:raise LocalError('local_hash_mismatch')
    with path.open('rb') as stream:
        header_size=int.from_bytes(stream.read(4),'big')
        if not 0<header_size<=65536 or b'OSMHeader' not in stream.read(header_size):
            raise LocalError('local_pbf_invalid')
    available=all(importlib.util.find_spec(x) is not None for x in ('osmium','psutil'))
    return {'file_bytes':size,'sha256':manifest.sha256,'license':manifest.license,
        'attribution':manifest.attribution,'data_version':manifest.data_version,
        'downloaded_at':manifest.downloaded_at.isoformat(),'synthetic':manifest.synthetic,
        'provenance_status':'operator_declared_hash_checked','parser_available':available,
        'native_structure_checked':False,'estimated_worker_rss_ceiling_mb':limits.max_rss_mb,
        'wall_clock_limit_seconds':limits.max_seconds,'network_requests':0,'estimated_api_usd':0}


def _parse(path: str,manifest_data: dict,request_data: dict,limit_data: dict,tag_path: str | None,
           boundary_wkt: str | None=None, singapore=False, company_names=(),target_industries=False,
           coverage_keywords=None) -> tuple[dict,dict]:
    """Consume ephemeral pyosmium views immediately; never retain native objects."""
    import osmium
    manifest=ExtractManifest.model_validate(manifest_data);req=SearchRequest.model_validate(request_data)
    regional = singapore == 'geofabrik_sg_contacts'
    contacts = regional or singapore == 'bbbike_sg_contacts'
    coverage=None
    if coverage_keywords is not None:
        if singapore!='bbbike_sg_contacts':
            raise LocalError('pbf_sg_provenance_required')
        from .osm import sg_coverage_levels
        from ..lead_collection.osm_coverage import Coverage
        coverage=Coverage()
    limits=(RegionalContactLimits if regional else SingaporePbfLimits if singapore else LocalLimits).model_validate(limit_data)
    if contacts:
        from ..lead_collection.osm_package import contact_tags, singapore_pbf_review_scope
        from ..search_planning.catalog import load_catalog
        from ..search_planning.geography import load_boundary
        root = Path(__file__).resolve().parents[3]/'config'
        area = load_catalog(root).area('5fc98424-0388-5a16-bba1-2b5dc04e5fb5')
        boundary_wkt = load_boundary(area).geometry.wkt
        if not regional:
            require_singapore_extract(manifest)
        if ((regional and (manifest.source_url != GEOFABRIK_SG or manifest.country_codes != ['MY','SG','BN']))
                or (not regional and req.max_records>50)
                or req.country_code != 'SG' or not target_industries or company_names
                or req.bbox != singapore_pbf_review_scope(root)['bbox']):
            raise LocalError('pbf_sg_provenance_required')
    elif singapore:require_singapore_extract(manifest)
    if company_names and not singapore:raise ValueError('sg_review_scope_required')
    from ..lead_collection.cross_source import _name_parts
    names={_name_parts(name,'SG')[1] for name in company_names}
    mappings=load_tags(Path(tag_path) if tag_path else None)
    if target_industries:
        if not singapore:raise ValueError('sg_review_scope_required')
    selected=box(*req.bbox)
    if boundary_wkt: selected=selected.intersection(wkt.loads(boundary_wkt))
    if selected.is_empty or not selected.is_valid:raise ValueError('Invalid local geographic scope')
    factory=osmium.geom.WKTFactory();by_id={};sizes={};pending={};metrics={
        'primitive_elements_scanned':0,'derived_areas_seen':0,'tag_candidates_seen':0,
        'outside_bbox':0,'unresolved_geometry':0,'invalid_records':0,'area_assembly_passes':2,
        'primitive_count_excludes_native_relation_prescan':True,'network_requests':0,'result_content_bytes':0,
        'administrative_geometry_filter_applied':bool(boundary_wkt)}
    if target_industries:
        metrics.update(industry_matches_before_geography=0,named_industry_matches=0,
                       operator_industry_matches=0,website_industry_matches=0,identity_rejected=0,
                       in_scope_valid_observations=0,duplicate_source_observations=0)
    truncated=False
    # Area assembly resolves multipolygon relations; pyosmium performs a relation
    # pre-pass. Worker RSS/deadline cover it even though primitive counts do not.
    processor=osmium.FileProcessor(path).with_locations().with_areas()
    if coverage is not None:
        processor=processor.with_filter(osmium.filter.KeyFilter('name','name:en','operator'))
        metrics['primitive_count_excludes_native_name_filter']=True
    elif names:
        processor=processor.with_filter(osmium.filter.KeyFilter('name','name:en','operator'))
        metrics['primitive_count_excludes_native_name_filter']=True
    elif target_industries:
        processor=processor.with_filter(osmium.filter.KeyFilter('industrial','man_made','landuse','office','shop','craft'))
        metrics['primitive_count_excludes_native_industry_prefilter']=True
    for obj in processor:
        if not obj.is_area():
            if metrics['primitive_elements_scanned']>=limits.max_scan_elements:truncated=True;break
            metrics['primitive_elements_scanned']+=1
        else:metrics['derived_areas_seen']+=1
        native_tags=obj.tags
        if names and not any(_name_parts(name,'SG')[1] in names for key in ('name','name:en','operator')
            if (name:=native_tags.get(key))):continue
        if coverage is not None:
            levels=sg_coverage_levels(native_tags,mappings,coverage_keywords)
            if not levels:continue
        elif target_industries:
            if not sg_target_categories(native_tags,mappings):continue
            metrics['industry_matches_before_geography']+=1
        elif not any(all(v in native_tags.get(k,'').split(';') for k,v in m['selector'].items()) for m in mappings):continue
        tags={str(t.k):str(t.v) for t in native_tags}
        if contacts:
            if tags.get('addr:country','SG').upper() not in ('SG','SGP','SINGAPORE'):
                continue
            tags=contact_tags(tags)
        if target_industries:
            identities=[tags[key] for key in ('name','name:en','operator') if tags.get(key)]
            metrics['named_industry_matches']+=bool(tags.get('name') or tags.get('name:en'))
            metrics['operator_industry_matches']+=bool(tags.get('operator'))
            metrics['website_industry_matches']+=bool(tags.get('website') or tags.get('contact:website'))
            if not identities or any('@' in label or '://' in label for label in identities):
                metrics['identity_rejected']+=1
                continue
        if len(tags)>100 or any(len(k)>200 or len(v)>2000 for k,v in tags.items()):
            metrics['invalid_records']+=1;continue
        kind=('way' if obj.from_way() else 'relation') if obj.is_area() else obj.type_str()
        kind={'n':'node','w':'way','r':'relation'}.get(kind,kind)
        identity=int(obj.orig_id()) if obj.is_area() else int(obj.id);key=f'{kind}/{identity}'
        raw={'type':kind,'id':identity,'version':int(obj.version),'tags':tags,
             'timestamp':obj.timestamp.isoformat() if obj.timestamp else None}
        if obj.is_relation():
            pending[key]=raw
            continue
        metrics['tag_candidates_seen']+=1
        try:
            if obj.is_node():geometry=wkt.loads(factory.create_point(obj.location))
            elif obj.is_area():
                vertices=sum(len(r) for r in obj.outer_rings())
                vertices+=sum(len(inner) for outer in obj.outer_rings() for inner in obj.inner_rings(outer))
                if vertices>limits.max_geometry_vertices:raise ValueError('geometry limit')
                geometry=wkt.loads(factory.create_multipolygon(obj))
            else:
                if len(obj.nodes)>limits.max_geometry_vertices:raise ValueError('geometry limit')
                geometry=wkt.loads(factory.create_linestring(obj.nodes))
            if geometry.is_empty or not geometry.is_valid:raise ValueError('invalid geometry')
            if key in pending:raw=pending.pop(key)
            if not geometry.intersects(selected):metrics['outside_bbox']+=1;continue
            if contacts and not selected.covers(geometry.representative_point()):
                metrics['outside_bbox']+=1;continue
            if target_industries:
                metrics['in_scope_valid_observations']+=1
                metrics['duplicate_source_observations']+=key in by_id
            if coverage is None and key not in by_id and len(by_id)>=req.max_records:
                metrics['max_records_reached']=True
                truncated=True
                break
            # Use a point on the observed in-scope geometry, never guessed coordinates.
            point=geometry.intersection(selected).representative_point()
            if kind=='node':raw.update(lon=point.x,lat=point.y)
            else:raw['center']={'lon':point.x,'lat':point.y}
            candidate=adapt_osm(raw,req.country_code,req.region,mappings,sg_target_review=target_industries)
            if coverage is not None:
                coverage.observe(candidate,levels)
                continue
            candidate.metadata.update(coordinate_kind='node' if kind=='node' else 'in_scope_geometry_representative_point',
                geometry_type=geometry.geom_type,geometry_wkt=geometry.wkt,
                element_kind=kind,object_version=raw['version'],extract_sha256=manifest.sha256,
                extract_version=manifest.data_version,extract_source_url=manifest.source_url,
                extract_downloaded_at=manifest.downloaded_at.isoformat(),synthetic=manifest.synthetic,
                attribution=manifest.attribution,identity_kind='osm_element_not_verified_legal_entity')
            size=len(candidate.model_dump_json().encode('utf-8'))
            total=metrics['result_content_bytes']-sizes.get(key,0)+size
            if total>limits.max_result_mb*1024*1024:truncated=True;break
            metrics['result_content_bytes']=total;sizes[key]=size
            by_id[key]=candidate
        except Exception:
            metrics['unresolved_geometry']+=1
    metrics['unresolved_geometry']+=len(pending)
    if coverage is not None:
        metrics['coverage']=coverage.summary()
        by_id=coverage.sample(req.max_records)
    batch=SearchBatch(candidates=list(by_id.values()),returned=len(by_id),queries=0,
        invalid=metrics['invalid_records'],truncated=truncated,
        exhaustive=not truncated and not metrics['unresolved_geometry'] and not metrics['invalid_records'],
        source_version=manifest.data_version,scope='local_pbf_selected_tags_bbox')
    return batch.model_dump(mode='json'),metrics


def _worker(connection,path: str,manifest: dict,request: dict,limits: dict,tag_path: str | None,boundary_wkt: str | None,
            singapore=False,company_names=(),target_industries=False,coverage_keywords=None):
    try:connection.send({'result':_parse(path,manifest,request,limits,tag_path,boundary_wkt,singapore,company_names,target_industries,coverage_keywords)})
    except Exception:connection.send({'error':'local_pbf_parse_failed'})
    finally:connection.close()


class LocalOSMSource:
    """SourceAdapter-compatible local mode; transport is intentionally unused."""
    mode='local'
    def __init__(self,transport=None,options: dict | None=None,*,singapore_limits: SingaporePbfLimits|None=None,
                 company_names=(),target_industries=False,bbbike_contacts=False):
        options=options or {};self.path=Path(options.get('path',''))
        self.manifest=checked_manifest(options.get('manifest',{}))
        if type(singapore_limits) is RegionalContactLimits:
            if (self.manifest.source_url != GEOFABRIK_SG or self.manifest.country_codes != ['MY','SG','BN']
                    or not target_industries or company_names):
                raise LocalError('pbf_sg_provenance_required')
            self.singapore='geofabrik_sg_contacts'
        else:
            if singapore_limits is not None:require_singapore_extract(self.manifest)
            self.singapore=singapore_limits is not None
        if bbbike_contacts:
            if type(singapore_limits) is not SingaporePbfLimits or not target_industries or company_names:
                raise LocalError('pbf_sg_provenance_required')
            self.singapore='bbbike_sg_contacts'
        if company_names and (not self.singapore or not 1<=len(company_names)<=20 or any(not isinstance(name,str) or not 5<=len(name)<=250 for name in company_names)):
            raise ValueError('sg_review_company_scope')
        self.company_names=tuple(company_names)
        if target_industries and (not self.singapore or self.company_names):raise ValueError('sg_review_scope_required')
        self.target_industries=target_industries
        self.limits=singapore_limits or LocalLimits(**{k:v for k,v in options.items() if k in LocalLimits.model_fields})
        self.tag_path=options.get('tag_config');self.boundary_wkt=options.get('boundary_wkt');self.statistics={}

    def search(self,request: SearchRequest,*,coverage_keywords=None) -> SearchBatch:
        self.statistics=preflight(self.path,self.manifest,self.limits)
        if not self.statistics['parser_available']:raise LocalError('local_dependency_missing')
        if request.country_code not in self.manifest.country_codes:raise LocalError('local_country_mismatch')
        batch,metrics=supervised_pbf(_worker,(str(self.path),self.manifest.model_dump(mode='json'),
            request.model_dump(mode='json'),self.limits.model_dump(),self.tag_path,self.boundary_wkt,self.singapore,self.company_names,
            self.target_industries,coverage_keywords),
            self.limits,self.statistics)
        self.statistics.update(metrics)
        if _hash(self.path)!=self.manifest.sha256:raise LocalError('local_hash_mismatch')
        self.statistics['native_structure_checked']=True
        return SearchBatch.model_validate(batch)


def supervised_pbf(target,args,limits,statistics):
    """Run a native PBF parse behind the same deadline and memory guard."""
    import psutil
    context=multiprocessing.get_context('spawn')
    receiver,sender=context.Pipe(duplex=False)
    worker=context.Process(target=target,args=(sender,*args),daemon=True)
    start=time.monotonic();peak=0
    try:
        worker.start()
        sender.close()
        while True:
            try:peak=max(peak,psutil.Process(worker.pid).memory_info().rss)
            except psutil.NoSuchProcess:pass
            if peak>limits.max_rss_mb*1024*1024:raise LocalError('local_memory_limit')
            if time.monotonic()-start>limits.max_seconds:raise LocalError('local_time_limit')
            if receiver.poll(.02):
                try:result=receiver.recv()
                except EOFError:raise LocalError('local_pbf_parse_failed') from None
                break
            if not worker.is_alive():raise LocalError('local_pbf_parse_failed')
        if 'error' in result:raise LocalError(result['error'])
        return result['result']
    finally:
        if worker.pid is not None:
            if worker.is_alive():worker.terminate()
            worker.join(timeout=2)
        sender.close()
        receiver.close()
        statistics.update(duration_seconds=round(time.monotonic()-start,3),peak_rss_bytes=peak,
            memory_measurement='sampled worker RSS, includes native parser; not machine-wide peak')


def backup_local_database(path: Path) -> str | None:
    """Backup an existing SQLite database before a local-mode mutation."""
    if not path.exists():return None
    backup=path.parent/'backups'/f'before_local_{uuid4().hex}.sqlite3';backup.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as old,sqlite3.connect(backup) as copy:
        old.backup(copy)
        if copy.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise LocalError('backup_integrity_failed')
    return str(backup)


def import_local(config,providers,source: LocalOSMSource,request: SearchRequest,polygon,*,allow_synthetic: bool=False) -> dict:
    """Explicit local import into the same isolated ODbL store, never central companies."""
    from ..classifier import classify
    from ..rules import rule_hash
    from .odbl_store import ODbLStore
    from .policy import require_fields
    from .service import database_path
    path=Path(providers.providers['osm'].options['database'])
    if path.resolve()==database_path(config).resolve():raise LocalError('odbl_database_must_be_separate')
    if source.manifest.synthetic and not allow_synthetic:raise LocalError('synthetic_import_denied')
    if allow_synthetic and path.resolve()==Path('data/osm_leads.sqlite3').resolve():raise LocalError('synthetic_import_denied')
    source.boundary_wkt=polygon.wkt
    batch=source.search(request)
    # Read and validate fully before any persistence; no partial import on parser failure.
    backup=backup_local_database(path)
    store=ODbLStore(path);counts={'new_records':0,'duplicate_source_records':0,'industry_candidates':0,
        'outside_polygon':0,'human_confirmed':0,'company_entities':None,'network_requests':0,'estimated_api_usd':0,
        'versions_advanced':0,'same_older_or_unknown_versions_preserved':0}
    for candidate in batch.candidates:
        if not polygon.covers(Point(candidate.longitude,candidate.latitude)):
            counts['outside_polygon']+=1;continue
        require_fields('osm',set(candidate.model_dump()),'odbl',providers.field_policies)
        match=classify(candidate.model_copy(update={'company_name':candidate.company_name or ''}),
            config.industries,config.scoring,config.taxonomy_map,config.roles)
        new=store.save_local(candidate,match.model_dump(),rule_hash(config))
        counts['versions_advanced']+=store.last_save_decision=='version_advanced_history_retained'
        counts['same_older_or_unknown_versions_preserved']+=store.last_save_decision=='retained_same_or_newer_or_unknown_version'
        counts['new_records']+=bool(new);counts['duplicate_source_records']+=not new
        counts['industry_candidates']+=match.status in {'matched','review'}
    return {**counts,'mode':'local','synthetic':source.manifest.synthetic,'data_available':True,
        'returned_candidates':batch.returned,'truncated':batch.truncated,'exhaustive_selected_query':batch.exhaustive,
        'full_administrative_coverage':False,'source_version':batch.source_version,'resources':source.statistics,
        'backup':backup}
