"""Execute one explicitly selected, freshly checked free-source task."""
from __future__ import annotations
import json
from pathlib import Path
import sqlite3
from shapely.geometry import box
from .catalog import Catalog
from .geography import load_boundary
from .planner import plan,catalog_hash
from .rules import RuleStore,utc_now,next_due
from ..config import Config,Country,Region
from ..geo import Boundary
from ..multi_source.config import ProviderConfig
from ..multi_source.service import database_path,search_source
from ..multi_source.types import SearchRequest


def classifier_config(catalog: Catalog,base: Config,task: dict) -> Config:
    """Reuse conservative legacy classification; planning subtypes are not verified facts."""
    config=base.model_copy(deep=True);scope=task['geographic_scope'];country=catalog.country(scope['country_id']);area=catalog.area(scope['area_id'])
    if not any(x.code==country.code for x in config.countries):config.countries.append(Country(code=country.code,iso3=country.iso3,name=country.name))
    if not any(x.name==area.name and x.country_code==country.code for x in config.regions):
        config.regions.append(Region(country_code=country.code,name=area.name,admin_level=area.admin_level or 'ADM1',boundary_names=[area.name]))
    old_ids={catalog.industry(x).legacy_industry_id for x in task['industry_scope']}
    # Limit dispatch to the requested terms, but classify actual business
    # descriptions with all configured industries, including other sectors.
    if not old_ids.issubset({x.id for x in config.industries}):raise ValueError('Legacy industry adapter missing; configure classifier before execution')
    enabled={x.legacy_industry_id for x in catalog.industries if x.enabled and
             (not x.countries or country.code in x.countries)}
    config.industries=[x for x in config.industries if x.id in enabled | old_ids]
    for old in config.industries:
        old.description_keywords={lang:list(words) for lang,words in old.keywords.items()}
        scoped=[x for x in task['industry_scope'] if catalog.industry(x).legacy_industry_id==old.id]
        positives={}
        excludes={k:list(v) for k,v in old.exclude.items()}
        for identity in scoped:
            for k in task['keywords'][identity]:positives.setdefault(k['language'],[]).append(k['text'])
            for k in catalog.words(identity,country.code,area.id,'exclude'):excludes.setdefault(k.language,[]).append(k.text)
        old.keywords={lang:list(dict.fromkeys(words)) for lang,words in positives.items()}
        old.exclude={lang:list(dict.fromkeys(words)) for lang,words in excludes.items()}
    return config


def execute(catalog: Catalog,config: Config,providers: ProviderConfig,task: dict,*,adapter=None) -> dict:
    from ..multi_source.types import ProviderError
    if adapter is None:
        raise ProviderError('worker_execution_required')
    from ..multi_source.service import require_offline_adapter
    require_offline_adapter(adapter)
    """Refresh plan, atomically claim task, never retry a claimed failed/cancelled task."""
    if task.get('provider')=='google_places':raise ValueError('New google authorization requires the existing dedicated validation workflow')
    if task.get('provider') not in {'osm','overture'}:raise ValueError('Unsupported provider')
    path=database_path(config)
    from ..multi_source.service import require_offline_database
    require_offline_database(path)
    store=RuleStore(path,catalog,providers)
    store.require_migration()
    with sqlite3.connect(path) as con:
        if con.execute('SELECT 1 FROM planning_executions WHERE task_id=?',(task['task_id'],)).fetchone():raise ValueError('Task already claimed; historical markers cannot be reused')
    rules=[store.get(x) for x in task['rule_ids']]
    preview=plan(catalog,providers,rules,path,max_tiles=1,tile_indexes=[task['geographic_scope']['tile_index']])
    fresh=next((x for x in preview['tasks'] if x['task_id']==task['task_id']),None)
    if not fresh or fresh['catalog_hash']!=catalog_hash(catalog):raise ValueError('Stale task configuration; generate a fresh preview')
    if fresh['task_status']!='ready':raise ValueError('Task blocked: '+','.join(fresh['blocked_reasons']))
    ignore={'task_status','blocked_reasons'}
    canonical=lambda x:json.dumps({k:v for k,v in x.items() if k not in ignore},sort_keys=True,ensure_ascii=False)
    if canonical(task)!=canonical(fresh):raise ValueError('Task parameters do not match current plan')
    now=utc_now();scope=fresh['geographic_scope'];provider=fresh['provider'];raw=json.dumps(fresh,ensure_ascii=False)
    area=catalog.area(scope['area_id']);polygon=load_boundary(area)
    boundary=Boundary(polygon.geometry.intersection(box(*scope['bbox'])),polygon.source_url,polygon.license,polygon.boundary_id)
    local_config=classifier_config(catalog,config,fresh);local_providers=providers.model_copy(deep=True)
    spec=local_providers.providers[provider]
    # Extend only this reviewed task's free provider scope, not global provider settings.
    spec.countries=[scope['country_code']];spec.regions=[scope['name']]
    resources=fresh['expected_resource_limit'];limits=local_providers.limits[provider]
    limits.max_requests_per_run=min(limits.max_requests_per_run,resources['max_requests']);limits.retries=0
    limits.max_response_mb=min(limits.max_response_mb,resources['max_read_mb'])
    if provider=='overture':spec.options.update(release=fresh['source_version'],max_read_mb=resources['max_read_mb'])
    request=SearchRequest(country_code=scope['country_code'],region=scope['name'],bbox=scope['bbox'],
        queries=['configured facility tags' if provider=='osm' else 'bounded versioned places'],max_pages=1,max_records=resources['max_records'])
    with sqlite3.connect(path) as con:
        con.execute('BEGIN IMMEDIATE')
        if con.execute("SELECT count(*) FROM planning_executions WHERE status='running'").fetchone()[0]>=catalog.settings.max_parallel_tasks:
            raise ValueError('Parallel task limit')
        if con.execute("SELECT 1 FROM planning_executions WHERE status='running' AND area_id=? AND provider_id=?",(area.id,provider)).fetchone():
            raise ValueError('Scope already running')
        # Frequency/configuration is checked again inside the claim transaction.
        for r in rules:
            current=con.execute('SELECT rule_version,last_run_at,next_eligible_at FROM planning_rules WHERE id=? AND deleted=0',(r.id,)).fetchone()
            if not current or current!=(r.rule_version,r.last_run_at,r.next_eligible_at):raise ValueError('Rule changed before claim')
        try:con.execute('INSERT INTO planning_executions VALUES (?,?,?,?,?,?,?,?,?,?)',(fresh['task_id'],raw,provider,area.id,'running',now.isoformat(),None,None,'{}',None))
        except sqlite3.IntegrityError:raise ValueError('Task already claimed') from None
    result=None;code=None;status='failed'
    try:
        result=search_source(local_config,local_providers,provider,request,boundary=boundary,adapter=adapter)
        status=result['status'];code=result.get('error_code')
        result.update(planning_task_id=fresh['task_id'],area_id=area.id,planned_industry_scope=fresh['industry_scope'],
            classifier_granularity='legacy conservative categories',coverage_note='Selected tags/records within one tile; no full regional coverage claim')
    except KeyboardInterrupt:
        code='cancelled';status='cancelled';raise
    except Exception:
        # Never persist arbitrary exceptions or source responses.
        code='task_execution_failed';raise ValueError(code) from None
    finally:
        ended=utc_now().isoformat()
        with sqlite3.connect(path) as con:
            con.execute('UPDATE planning_executions SET status=?,ended_at=?,provider_run_id=?,statistics_json=?,error_code=? WHERE task_id=?',
                (status,ended,result.get('run_id') if result else None,json.dumps(result or {}),code,fresh['task_id']))
            for r in rules:
                due=next_due(r.search_frequency,now)
                con.execute('UPDATE planning_rules SET last_run_at=?,next_eligible_at=? WHERE id=?',
                    (now.isoformat(),due.isoformat() if due else None,r.id))
    return result
