"""Independent, revocable Owner permission. Does not alter the old r83 trial."""
from types import SimpleNamespace
from uuid import uuid4
from urllib.parse import urlsplit
import re

import d4_workspaces as ws
import dev_cidb_review as review
import dev_map_review as base
from dev_local_owner import DevLocalOwner
from verdantrock_leads.worker.service import WorkerService
from verdantrock_leads.worker.contracts import WorkerError

KIND='interactive_map_view_v1'
ACTION='interactive_map_view_review'
ORIGIN='https://tiles.openfreemap.org'
STYLE=ORIGIN+'/styles/liberty'
META=ORIGIN+'/planet'
CITIES='https://download.geonames.org/export/dump/cities500.zip'
SEARCH='https://photon.komoot.io/api/'
ROUTE='https://valhalla1.openstreetmap.de/route'


def intent(parent,revision,*,public=False,revoke=False):
    services={'openfreemap':dict(origin=ORIGIN,interval=.1,parallel=3,actions=['style','metadata','view']),
              'geonames_cities':dict(url=CITIES,requests=1,daily=1,interval=3,bytes=25_000_000)}
    if public:
        services.update(photon_interactive=dict(url=SEARCH,interval=2,daily=10,manual=True),
                        valhalla_interactive=dict(url=ROUTE,interval=2,daily=10,manual=True))
    return dict(binding=parent['binding'],parent=parent['revision'],revision=revision,
        services=services,cost=0,bytes=4_000_000,public=public,revoked=revoke,
        default_online=True,offline_download=False,foreground_only=True,
        enterprise_upload=False,private_locations=False,until_revoked=True)


def current(owner,worker,*,include_revoked=False):
    parent=base.local_read(owner,worker)
    with owner.service.connect() as db:
        value,actor=review._latest(db,SimpleNamespace(management=owner.service),KIND,ACTION)
    if not value:raise WorkerError('authorization_missing')
    if (actor!=parent['binding']['owner'] or value!=intent(parent,value['revision'],
            public=value.get('public'),revoke=value.get('revoked'))):raise WorkerError('authorization_scope')
    if value['revoked'] and not include_revoked:raise WorkerError('authorization_revoked')
    return value


def permitted(scope,source,channel,url):
    if source not in scope['services'] or scope['revoked'] or scope['cost']!=0:return False
    if source=='openfreemap':
        return (channel=='style' and url==STYLE or channel=='metadata' and url==META or
            channel=='view' and re.fullmatch(r'https://tiles\.openfreemap\.org/planet/(?:[a-zA-Z0-9_-]{1,64}/)?\d{1,2}/\d{1,5}/\d{1,5}\.pbf',url) is not None)
    if source=='geonames_cities':return url==CITIES and channel=='download'
    if not scope['public']:return False
    parsed=urlsplit(url)
    return bool(parsed.query and not parsed.fragment and (
        source=='photon_interactive' and channel=='search' and url.startswith(SEARCH+'?') or
        source=='valhalla_interactive' and channel=='route' and url.startswith(ROUTE+'?')))


def decide(*,public=False,revoke=False):
    import windows_dev as w
    home=w.local_workspace(create=False)
    with ws.file_lock(home/'dev-standing-review.lock'):
        config=w.validate_local(home)
        owner=DevLocalOwner(home)
        employee=owner.require_existing(config)
        worker=WorkerService(home/'worker.sqlite3')
        parent=base.local_read(owner,worker)
        try:previous=current(owner,worker,include_revoked=True)
        except WorkerError as e:
            if e.code!='authorization_missing':raise
            previous=None
        if revoke:
            if not previous or previous['revoked']:return 'inactive'
            public=previous['public']
        elif previous and previous['public']==public and not previous['revoked']:return 'active'
        key=str(uuid4())
        payload=intent(parent,key,public=public,revoke=revoke)
        prompt=('撤销此工作区的在线地图权限，保留本机离线地图及业务资料？' if revoke else
          '绿磐科技内部地图 · 同意代表企业按 openfreemap.org/tos/ 使用。\n'
          '在本人浏览企业地图时默认连接 tiles.openfreemap.org，按需获取样式、目录和当前视野图块。'
          '本机长期有效至撤销或绑定失效，零费用，不设每日次数及单次时长，最多 3 路并发。'
          '服务商可见 IP 和浏览区域。可切换离线，不批量下载或持久存储在线图块。\n'
          '另允许一次从 download.geonames.org 下载全球公共城市地名 cities500.zip，最多 25 MB，仅在本机索引。\n'
          +('本人单独点击确认时允许偶尔向 photon.komoot.io 发送公开地名、向 valhalla1.openstreetmap.de 发送两个公开地点坐标。'
            '两项仅供偶发查询，间隔至少 2 秒，本机每项每天至多 10 次。此次确认包括各一次柏林公开地标检索和公共地标间路线验证。第三方可能记录请求。\n' if public else '')
          +'不发送企业资料、私人标记及设备位置，不允许后台采集。确认以上范围？')
        signed,actor,active=review.review(home,config,prompt,title='企业地图 · 默认在线与离线备用')
        if signed.directory!=home or actor!=employee or base.local_read(signed,active)!=parent:
            raise WorkerError('authorization_scope')
        writer=SimpleNamespace(service=review.write_service(signed),_current=signed._current,_reusable=signed._reusable)
        review.retry_busy(lambda:review.sign(writer,actor,config,KIND,ACTION,key,payload))
        if current(signed,active,include_revoked=True)!=payload:raise WorkerError('authorization_scope')
        return 'revoked' if revoke else 'approved'


if __name__=='__main__':
    import sys
    args=sys.argv[1:]
    if args not in (['--view'],['--public'],['--revoke']):raise ValueError('scope')
    print(decide(public=args==['--public'],revoke=args==['--revoke']))
