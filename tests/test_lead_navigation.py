"""Only synthetic enterprise data. Never launch a browser during tests."""
from urllib.parse import urlsplit,parse_qs
import sys
from pathlib import Path
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from dev_navigation import destinations, prepare, build_link


def company(country='cn',**fields):
    row=dict(country=country,id=country+':private',name='测试构件 & 材料 + 工厂',addressLabel='企业联系地址',
             address='测试园区 1 号',city='珠海市' if country=='cn' else '',sites=[],locations=[],
             contact='never@example.invalid',address_key='local-secret',revision=0)
    return dict(row,**fields)


def point(precision='street',**changes):
    return dict(dict(lon=113.4,lat=22.2,crs='WGS84',address='测试园区 1 号',purpose='contact',
                     verified=precision=='manual',precision=precision,source='fixture'),**changes)


def test_search_never_routes_approximate_or_unlocated_points():
    for cc in ('cn','my','vn','sg'):
        for points in ([],[point()],[point('locality')],[point('company_place')],[point('manual_approximate')]):
            row=company(cc,locations=points)
            site=destinations(row)[0]
            assert site['choices']==['company','address']
            for action in ('company','address'):
                link=build_link(row,site,action,True)
                url=urlsplit(link)
                assert url.scheme=='https' and url.hostname==('uri.amap.com' if cc=='cn' else 'www.google.com')
                args=parse_qs(url.query)
                assert 'never' not in link and 'private' not in link and '113.4' not in link
                label=args['keyword' if cc=='cn' else 'query'][0]
                assert (row['name'] if action=='company' else row['address']) in label
                if cc=='cn':assert args['city']==['珠海市']
            with pytest.raises(ValueError):build_link(row,site,'route',True)


def test_marker_wgs84_axis_and_platform_chooses_origin():
    row=company(locations=[point('address')])
    site=destinations(row)[0]
    uri=urlsplit(build_link(row,site,'point',True))
    assert uri.path=='/marker'
    assert parse_qs(uri.query)['coordinate']==['wgs84']
    assert parse_qs(uri.query)['position']==['113.400000,22.200000']
    assert 'route' not in site['choices']
    row=company('sg',locations=[point('address',lon=103.8,lat=1.35)])
    site=destinations(row)[0]
    link=build_link(row,site,'route',True)
    args=parse_qs(urlsplit(link).query)
    assert args['travelmode']==['driving'] and args['destination']==[row['address']+', Singapore']
    assert 'point' not in site['choices'] and '103.800000' not in link
    assert 'origin' not in args and 'dir_action' not in args
    row['locations']=[point('manual',purpose='entrance',lat=1.35,lon=103.8)]
    site=destinations(row)[0]
    assert 'dir_action=navigate' in build_link(row,site,'route',True)
    assert 'dir_action' not in build_link(row,site,'route',False)


def test_multi_site_keeps_address_and_confirmation_scoped_to_one_destination():
    row=company('my',locations=[point('street'),point('manual',purpose='business',address='Other site',lon=102.2,lat=3.2)])
    settings=dict(platforms=['google'],profile='manual',revision='review')
    options=prepare(row,settings)
    assert len(options['sites'])==2
    first,second=options['sites']
    assert 'route' not in first['choices'] and 'route' in second['choices']
    assert options['token']!=prepare(dict(row,revision=1),settings)['token']
    assert options['token']!=prepare(dict(row,locations=[]),settings)['token']
    assert not prepare(company(),settings)['available']
    assert not prepare(row,None)['available']
    assert 'local-secret' not in str(options) and 'never@' not in str(options)


def test_road_grade_is_a_nearby_preview_and_not_a_verified_gate():
    singapore=company('sg',locations=[point(road_level='road',lon=103.8,lat=1.36)])
    site=destinations(singapore)[0]
    assert site['nearby'] and not site['verified']
    for mobile in (False,True):
        args=parse_qs(urlsplit(build_link(singapore,site,'route',mobile)).query)
        assert args['destination']==['1.360000,103.800000']
        assert 'dir_action' not in args
    cn=company(locations=[point(road_level='road')])
    item=destinations(cn)[0]
    link=build_link(cn,item,'point',True)
    assert item['nearby'] and 'coordinate=wgs84' in link and 'callnative=1' in link
    assert 'route' not in item['choices']


def test_wrong_crs_out_of_market_and_unverified_coords_cannot_route():
    for p in (point('manual',crs='GCJ02'),point('manual',verified=False),
              point('manual',lat=0),point('address',lon=float('inf')),point('address',source='')):
        assert destinations(company(locations=[p]))[0]['choices']==['company','address']


def test_baidu_qr_requires_separate_grant_and_uses_same_selected_site(monkeypatch):
    from datetime import datetime,timezone
    from types import SimpleNamespace
    from uuid import uuid4
    from dev_navigation import _read,authorize_delivery,baidu_link
    import dev_navigation_review as review
    from verdantrock_leads.api.auth import ApiError
    from verdantrock_leads.worker.contracts import WorkerError
    row=company(locations=[point(road_level='road'),point('manual',address='另一家工厂',lon=113.52)])
    service=SimpleNamespace(owner=None,worker=None,authorize=lambda:({},SimpleNamespace(employee_id='owner')),
                            destination_row=lambda key:row)
    def grant(scope):return scope.policy({'owner':'owner'},str(uuid4()),datetime.now(timezone.utc))
    primary=grant(review.review_scope('manual'))
    extra=grant(review.baidu_scope())
    assert 'baidu' not in primary['platforms'] and not extra['device_location']
    monkeypatch.setattr(review,'current',lambda *_:primary)
    def expired(*_):raise WorkerError('authorization_expired')
    monkeypatch.setattr(review,'baidu_current',expired)
    old=_read(service,row['id'])[-1]
    assert old['provider']=='amap' and not old.get('baidu')
    monkeypatch.setattr(review,'baidu_current',lambda *_:extra)
    opts=_read(service,row['id'])[-1]
    assert opts['baidu'] and old['token']!=opts['token']
    def deliver(site,action='point'):
        return authorize_delivery(service,str(uuid4()),dict(id=row['id'],site=site['site'],confirmed=True,
                                  token=opts['token'],action=action,delivery='qr'))
    for site,x in zip(opts['sites'],('113.400000','113.520000'),strict=True):
        result=deliver(site)
        assert parse_qs(urlsplit(result['url']).query)['position']==[x+',22.200000']
        params=parse_qs(urlsplit(result['baidu_url']).query)
        assert params['location']==['22.200000,'+x] and params['coord_type']==['wgs84']
        assert not {'origin','address','phone','id'}&params.keys()
        assert 'never' not in str(result) and 'private' not in str(result)
    monkeypatch.setattr(review,'baidu_current',expired)
    with pytest.raises(ApiError) as e:deliver(opts['sites'][0])
    assert e.value.status==409
    raw=destinations(company())[0]
    for option in ['company','address']:
        link=urlsplit(baidu_link(company(),raw,option))
        assert link.path=='/place/search' and 'location' not in parse_qs(link.query)
    with pytest.raises(ValueError):baidu_link(company(),raw,'point')
    with pytest.raises(ValueError):baidu_link(company('my'),raw,'address')


def test_scope_does_not_share_contact_or_key_material():
    from dev_map_trial import approved_address
    from verdantrock_leads.worker.contracts import WorkerError
    grant={'markets':{'tianditu':['CN'],'sfmap':['CN'],'geoapify':['SG','MY','VN']}}
    for provider in ['tianditu','sfmap']:
        row=company(province='广东省')
        result=approved_address(grant,provider,row)
        assert result.startswith('珠海市') and row['contact'] not in result
        with pytest.raises(WorkerError):approved_address(grant,provider,company('vn'))
    for unsafe in ['office, foo@example.org','tel: +86 11111111','test https://foo.invalid/','联系人 15800008888']:
        with pytest.raises(ValueError):approved_address(grant,'geoapify',company('sg',address=unsafe))


def test_trial_cannot_silently_expand_and_never_writes_plaintext(tmp_path):
    import sqlite3
    from types import SimpleNamespace
    from uuid import uuid4
    from datetime import datetime,timezone
    from dev_navigation_review import review_scope
    from dev_navigation import reserve_handoff
    from verdantrock_leads.api.auth import ApiError
    from verdantrock_leads.multi_source.usage import UsageLedger
    path=tmp_path/'worker.sqlite3'
    UsageLedger(path)
    service=SimpleNamespace(worker=SimpleNamespace(path=path))
    scope=review_scope('trial').policy({},str(uuid4()),datetime.now(timezone.utc))
    def issue(index,key=None):
        reserve_handoff(service,scope,key or str(uuid4()),'private-company-'+str(index),'google','company')
    key=str(uuid4())
    issue(0,key)
    with pytest.raises(ApiError):issue(0,key)
    for n in range(1,6):issue(n)
    with pytest.raises(ApiError):issue(6)
    for _ in range(6):issue(0)
    with pytest.raises(ApiError):issue(0)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT count(*),sum(cost_microusd) FROM provider_usage").fetchone()==(12,0)
    assert b'private-company' not in path.read_bytes()


def test_navigation_routes_recheck_active_row_grant_and_site(monkeypatch,tmp_path):
    from datetime import datetime,timezone
    from uuid import uuid4
    from types import SimpleNamespace
    from fastapi import FastAPI,HTTPException
    from fastapi.testclient import TestClient
    from dev_navigation import install
    import dev_navigation_review as review
    from verdantrock_leads.api.auth import ApiError
    from verdantrock_leads.worker.contracts import WorkerError
    from verdantrock_leads.multi_source.usage import UsageLedger
    path=tmp_path/'worker.sqlite3'
    UsageLedger(path)
    grant=review.review_scope('manual').policy({'owner':'demo'},str(uuid4()),datetime.now(timezone.utc))
    def active(*_):
        if not grant:raise WorkerError('authorization_expired')
        return grant
    monkeypatch.setattr(review,'current',active)
    actor=SimpleNamespace(employee_id='demo')
    row=company('sg',locations=[point('manual',lon=103.8,lat=1.31,purpose='entrance')])
    entries=[row]
    svc=SimpleNamespace(owner=None,worker=SimpleNamespace(path=path),authorize=lambda:({},actor),
                        destination_row=lambda key:next((r for r in entries if r['id']==key),None))
    def safe(fn):
        try:return fn()
        except ApiError as e:raise HTTPException(e.status)
        except ValueError:raise HTTPException(422)
    app=FastAPI()
    install(app,svc,lambda _:lambda:actor,safe)
    url='/v1/enterprise-map/navigation'
    with TestClient(app) as client:
        current=client.get(url,params={'id':row['id']}).json()
        body=dict(id=row['id'],site=current['sites'][0]['site'],confirmed=True,action='route',
                  delivery='qr',token=current['token'])
        def post(**kw):
            return client.post(url,json=body|kw,headers={'idempotency-key':str(uuid4())})
        assert post().json()['url'].endswith('dir_action=navigate')
        assert post(url='https://example.invalid/').status_code==422
        assert post(confirmed=False).status_code==422
        assert post(site='a'*64).status_code==409
        row['revision']+=1
        assert post().status_code==409
        grant.clear()
        assert not client.get(url,params={'id':row['id']}).json()['available']
        assert post().status_code==403
        entries.clear()
        assert post().status_code==404
    assert not UsageLedger(path).connect().execute('select 1 from provider_usage').fetchone()
