"""Independent owner scope for local geographic layers, never a lead collection grant."""
from datetime import timedelta
import re
import sys

import dev_cidb_review as review

TITLE='LEAD-MAP-01 · 企业地图'
KIND='local_enterprise_map_v1'
ACTION='local_map_review'
SOURCE='local_enterprise_map'
PROMPT=('仅限本机内部企业地图。下载 Geofabrik 广东、马新文和越南区域包、Natural Earth 公共领域底图、GeoNames 地名及其官方分发文件。保留 OSM / ODbL 与 GeoNames 署名。\n'
        '只使用道路、区域、地名、公开地点名、地址和坐标。在本机匹配四国可见正式线索，允许保存人工确认或纠正，按原企业权限和期限读取。地图单独存放。\n'
        '90 天，每 UTC 日最多 30 次，间隔至少 3 秒，本轮累计最多 2 GB，费用 0 元。'
        '不外发任何企业名、地址、联系方式，不对外发布，不含 CRM、导出、自动联网、公共 Nominatim 批量查询或新增采集。是否批准？')
_PBF='https://download.geofabrik.de/asia/'
_NE='https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_'
URLS={
    'guangdong':_PBF+'china/guangdong-latest.osm.pbf',
    'malaysia':_PBF+'malaysia-singapore-brunei-latest.osm.pbf',
    'vietnam':_PBF+'vietnam-latest.osm.pbf',
    **{k:_NE+k+'.geojson' for k in ('land','roads','populated_places_simple','lakes','rivers_lake_centerlines')},
    **{'ne_'+k:'https://naturalearth.s3.amazonaws.com/10m_'+group+'/ne_10m_'+k+'.zip'
       for group,names in [('physical',['land','lakes','rivers_lake_centerlines']),('cultural',['roads','populated_places_simple'])] for k in names},
    **{'names_'+c:'https://download.geonames.org/export/dump/'+c+'.zip' for c in ('CN','SG','VN','MY')},
}


def permitted_url(key,url):
    seed=URLS.get(key)
    if not seed:
        return False
    if url==seed:
        return True
    if seed.endswith('-latest.osm.pbf'):
        base=seed.split('-latest')[0]
        filename=base.rsplit('/',1)[1]
        return bool(re.fullmatch(re.escape(base)+'(?:/'+re.escape(filename)+r')?-(?:latest|\d{6})\.osm\.pbf',url))
    return False


def policy(binding,key,now):
    return dict(binding=binding,revision=key,issued_at=now.isoformat(),valid_until=(now+timedelta(days=90)).isoformat(),
                provider=SOURCE,countries=['CN','MY','SG','VN'],products=dict(URLS),dated_pbf=True,
                fields=['roads','regions','labels','public_place','address','coordinates'],
                actions=['internal_basemap','local_match','manual_correction','visible_formal_only'],
                attribution=True,daily=30,interval=3,bytes=2_000_000_000,cost=0,crm=False,export=False,
                address_upload=False,automatic_network=False,revoked=False)


def current(owner,worker):
    return review.current(owner,worker,rules=sys.modules[__name__])


def local_read(owner,worker):
    """Only for already installed local layers. Original download and delivery grants stay separate."""
    from datetime import datetime
    from types import SimpleNamespace
    binding=review.dev_standing.binding_for(owner,worker)
    with owner.service.connect() as db:
        value,actor=review._latest(db,SimpleNamespace(management=owner.service),KIND,ACTION)
    if not value or actor!=binding['owner']:raise review.WorkerError('authorization_missing')
    issued=datetime.fromisoformat(value['issued_at'])
    if value!=policy(binding,value['revision'],issued) or issued>worker.clock():
        raise review.WorkerError('authorization_scope')
    return value


def issue():
    return review.issue(rules=sys.modules[__name__])
