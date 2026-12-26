"""Read-only task and source summaries for the authenticated normal desktop."""
import sqlite3

from verdantrock_leads.worker.contracts import WorkerError


def map_permissions(owner, connection, worker):
    """A map display permission never confers an execution permission."""
    from dev_sg_overture_review import current_permission
    from verdantrock_leads.worker import dev_standing
    grants={}
    try:
        permission=current_permission(owner,connection)
        grants['overture']=(dict(state='map',until=permission.grant.expires_at.isoformat())
                            if permission else dict(state='authorization_missing'))
    except (WorkerError,ValueError,OSError,sqlite3.Error):
        grants['overture']=dict(state='unknown')
    try:
        value,binding=dev_standing.latest(owner,worker)
        record=dev_standing.allowed(value,binding,worker.clock(),'acquire')
        grants['osm']=dict(state='active',until=value['valid_until'],daily=record['product_daily_requests'])
    except WorkerError as exc:
        grants['osm']=dict(state=exc.code)
    except (ValueError,OSError,sqlite3.Error):
        grants['osm']=dict(state='unknown')
    return grants


def activity_key(provider, operation):
    """Count each transaction against one published source, never expose raw query strings."""
    if provider == 'sg_bca':
        if operation=='bca_scale_page':
            return 'sg_scale'
        if operation=='bca_directory_lookup':
            return 'sg_query'
        return 'sg_bca'
    if provider == 'cn_gd_six':
        if operation.startswith('association') or operation in ('gd_green','gd_awards'):
            return 'cn_association'
        if operation.startswith('zh_'):return 'cn_zh'
        if operation in ('gz_green','gz_factory_2022'):return 'cn_gz'
        if operation.startswith('zs_'):
            return 'cn_zs'
        if operation.startswith('sz_'):
            return 'cn_sz'
        if operation.partition('_')[0] in ('zhuhai','shenzhen','guangzhou','foshan','zhongshan','yangjiang'):
            return 'cn_list'
        return 'cn_sites'
    if provider == 'cn_gd_readymix':
        return 'cn_zj' if operation.startswith('zj_') else 'cn_yf'
    if provider == 'cidb':
        return {'online':'my_convince','local':'my_ccpm','check':'my_ccpm'}.get(operation,'my_cidb')
    if provider == 'cream':
        return 'my_cream' if operation == 'cream' else 'my_sites'
    if provider == 'vn_materials':
        if operation.startswith('asem'):
            return 'vn_moit'
        if operation.startswith('sonla_site_'):
            return 'vn_sites'
        if operation in ('institute','prices','camau') or operation.startswith('pdf_'):
            return 'vn_institute'
        return 'vn_notices'
    return provider


def last_admissions(db,actor,grants):
    """Last actual write for each task, never a claim about the last run or current inventory."""
    entries={}
    for provider,grant in grants.items():
        if grant['state']!='active' or provider not in ('vn_materials','vn_yellowpages','vn_provincial',
                                                       'cidb','myhijau','cream','cn_gd_six'):
            continue
        row=db.execute("""SELECT a.at,json_extract(c.result,'$.added'),json_extract(c.result,'$.enriched')
                           FROM audit a JOIN commands c ON c.actor=a.actor AND c.operation_id=a.target
                           WHERE a.actor=? AND a.action=? AND a.result='success'
                           ORDER BY a.id DESC LIMIT 1""",(actor,provider+'_formal_admit')).fetchone()
        if not row:
            continue
        key='cn' if provider=='cn_gd_six' else 'vn' if provider.startswith('vn_') else provider
        if key not in entries or row[0]>entries[key]['at']:
            entries[key]=dict(at=row[0],added=row[1],enriched=row[2])
    return entries


def dashboard(db, day, directories, tasks, *, include_sg=False):
    grants = {}
    for key, directory in directories.items():
        try:
            scope,_ = directory.authorize()
            daily = scope['daily']
            if key == 'myhijau':
                from dev_myhijau_review import daily_limit
                daily = daily_limit(directory.owner,scope)
            grants[key] = dict(state='active',until=scope['valid_until'],daily=daily)
        except WorkerError as exc:
            grants[key] = dict(state=exc.code)
        except (sqlite3.Error, OSError, ValueError):
            grants[key] = dict(state='unknown')
    active = {k for k,g in grants.items() if g['state']=='active'}
    six=directories.get('cn_gd_six')
    if 'cn_gd_six' in active and hasattr(six,'extension'):
        # One quota bucket is shared across the original and supplemental documents.
        try:
            extra=six.extension()
            grants['cn_gd_history']=(dict(state='active',until=min(extra['valid_until'],grants['cn_gd_six']['until']))
                                     if extra else dict(state='authorization_missing'))
        except (WorkerError,ValueError,OSError,sqlite3.Error):
            grants['cn_gd_history']=dict(state='unknown')
    authorized = {'cn':'cn_gd_six' in active,
                  'vn':bool(active & {'vn_materials','vn_provincial','vn_yellowpages'})}
    snapshots = {key:task.status() for key,task in tasks.items()
                 if authorized.get(key,key in active)}
    activity = {}
    if include_sg:
        active.add('sg_bca')
    if active:
        placeholders = ','.join('?' for _ in active)
        scope = """AND (provider!='sg_bca' OR run_id IN (
                        SELECT id FROM worker_runs WHERE json_extract(spec_json,'$.scope.country_code')='SG'))""" if include_sg else ''
        usage = db.execute(f"""SELECT provider,operation,status,count(*),sum(substr(created_at,1,10)=?),
                         max(created_at),sum(cost_microusd) FROM provider_usage
                         WHERE provider IN ({placeholders}) {scope} GROUP BY provider,operation,status""",
                         (day,*sorted(active)))
        for provider,operation,status,n,today,latest,cost in usage:
            key = activity_key(provider,operation)
            item = activity.setdefault(key,dict(n=0,today=0,ok=0,errors=0,pending=0,latest='',cost=0))
            item['n'] += n
            item['today'] += today
            item['cost'] += cost
            item['latest'] = max(latest,item['latest'])
            bucket = 'ok' if status=='ok' else 'pending' if status in ('UNKNOWN','reserved') else 'errors'
            item[bucket] += n
    return dict(grants=grants,tasks=snapshots,activity=activity)
