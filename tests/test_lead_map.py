"""Synthetic map boundaries. Never dispatch live services from tests."""
from datetime import datetime,timezone
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))


def test_local_only_scope_and_fixed_downloads():
    import dev_map_review as review
    scope=review.policy({'owner':'fixture'},'r1',datetime.now(timezone.utc))
    assert scope['daily']==30 and scope['interval']==3 and scope['bytes']==2_000_000_000
    assert set(scope['countries'])=={'SG','MY','VN','CN'}
    assert not any(scope[k] for k in ('crm','export','automatic_network','address_upload','cost'))
    assert review.permitted_url('guangdong','https://download.geofabrik.de/asia/china/guangdong-261220.osm.pbf')
    for url in ('https://download.geofabrik.de/asia/china/jiangmen-latest.osm.pbf',
                'https://download.geofabrik.de/asia/china/guangdong-latest.osm.pbf?query=business',
                'http://download.geofabrik.de/asia/china/guangdong-latest.osm.pbf',
                'https://bad.invalid/asia/china/guangdong-latest.osm.pbf'):
        assert not review.permitted_url('guangdong',url)


def test_usage_limits_no_repeat_after_unknown_and_capped_size():
    import dev_map_assets as assets
    from verdantrock_leads.worker.contracts import WorkerError
    assert assets.allowance('guangdong',0,[])<=2_000_000_000
    assert assets.allowance('land',1_999_000_000,[])==1_000_000
    for name,size,prior in [('land',2_000_000_000,[]),('land',0,['reserved']),('land',0,['UNKNOWN']),('x',0,[])]:
        with pytest.raises(WorkerError):
            assets.allowance(name,size,prior)


def test_new_official_geofabrik_distribution_directory_keeps_region_and_host():
    from dev_map_review import permitted_url
    for key,path in [('guangdong','china/guangdong/guangdong-latest.osm.pbf'),('malaysia','malaysia-singapore-brunei/malaysia-singapore-brunei-261220.osm.pbf')]:
        assert permitted_url(key,'https://download.geofabrik.de/asia/'+path)
        assert not permitted_url(key,'https://download.geofabrik.de/asia/other/'+path)


def test_index_keeps_road_geometry_addresses_labels_and_separate_markets(tmp_path):
    import sqlite3
    from dev_map_index import Index,normalize,market
    index=Index(tmp_path/'fixture.sqlite3')
    index.record('CN','w42',[(113.00,22.1),(113.02,22.1)],{'highway':'primary','name':'示例大道'})
    index.record('CN','n1',[(113.01,22.1)],{'place':'city','name':'示例市'})
    index.record('MY','n2',[(102.2,3.7)],{'addr:street':'Jalan Test','addr:housenumber':'7','addr:postcode':'74000'})
    index.finish('example')
    with sqlite3.connect(index.path) as db:
        assert db.execute("select count(*) from geometry where kind='road'").fetchone()[0]==1
        assert db.execute("select count(*) from terms where term=? and kind='street'",('示例大道',)).fetchone()[0]==1
        assert db.execute("select count(*) from terms where kind='city'").fetchone()[0]==0
        assert db.execute("select count(*) from terms where kind='postcode'").fetchone()[0]==1
    assert normalize('Đường Tân An')=='duong tan an'
    assert market('malaysia',103.85,1.3)=='SG'
    assert market('guangdong',113.0,22.8)=='CN'


def test_conservative_locator_avoids_centroids_conflicts_and_cross_border_names(tmp_path):
    import sqlite3
    from dev_map_index import Index
    from dev_map_match import match_address
    idx=Index(tmp_path/'points.sqlite3')
    for k,x,y,t in [('a',113.47,22.19,{'place':'city','name':'珠海市'}),
                    ('b',113.48,22.16,{'highway':'secondary','name':'保西路'}),
                    ('c',110.16,20.35,{'highway':'secondary','name':'北水路'}),
                    ('d',113.49,22.16,{'highway':'primary','name':'双路街'}),
                    ('e',113.26,22.19,{'highway':'primary','name':'双路街'})]:
        idx.record('CN',k,[(x,y),(x+.001,y+.001)],t)
    idx.record('SG','s',[(103.8,1.32)],{'addr:housenumber':'12','addr:street':'Sample Road'})
    idx.record('MY','m',[(102.2,3.02)],{'addr:housenumber':'12','addr:street':'Sample Road'})
    idx.finish('fixture')
    with sqlite3.connect(idx.path) as db:
        place=match_address(db,'CN','珠海市香洲区保西路1号','珠海市')
        assert place['precision']=='street' and place['source_id']=='b'
        assert place['verified'] is False and place['crs']=='WGS84'
        for address in ['珠海市','珠海市北水路23号','珠海市双路街','珠海市双路街道']:
            assert match_address(db,'CN',address,'珠海市') is None
        hit=match_address(db,'SG','12 SAMPLE ROAD #10-16','')
        assert hit['precision']=='address' and hit['source_id']=='s'
        assert match_address(db,'SG','34 SAMPLE ROAD','') is None


def test_address_change_invalidates_position_but_contacts_do_not():
    from dev_map_match import address_key
    row=dict(id='cn:one',name='甲',country='cn',address='东湖路1号',addressLabel='注册地址',sites=[])
    assert address_key(row)==address_key(dict(row,contact='new'))
    assert address_key(row)!=address_key(dict(row,address='东湖路2号'))
    assert address_key(row)!=address_key(dict(row,id='cn:two'))
    assert address_key(row)!=address_key(dict(row,addressLabel='企业联系地址'))


def test_alternative_township_names_do_not_create_two_factories():
    from dev_enterprise_map import merge_manual
    a=dict(address='甲镇示例路30号',purpose='contact',matched='示例路',precision='street',
           source_id='w90',lat=22.1,lon=113.5)
    b=dict(a,address='乙镇示例路30号',purpose='listed')
    assert merge_manual([a,b],[])==[a]
    assert len(merge_manual([a,dict(b,address='乙镇示例路31号')],[]))==2
    assert len(merge_manual([a,dict(b,source_id='w91')],[]))==2
    assert len(merge_manual([a,b],[dict(b,verified=True)]))==2


def test_viewport_uses_real_clipped_roads_and_neighbor_labels(tmp_path):
    import sqlite3
    from dev_map_index import Index
    from dev_map_layers import features, bounds
    idx=Index(tmp_path/'geo.sqlite3')
    idx.record('CN','w1',[(112.9,22.1),(113.1,22.11)],{'name':'测试路','highway':'primary'})
    idx.record('CN','w2',[(110.1,21.2),(110.2,21.3)],{'name':'外区道路','highway':'primary'})
    idx.record('CN','n3',[(113.02,22.14)],{'place':'city','name':'测试区'})
    idx.finish('sample')
    with sqlite3.connect(idx.path) as db:
        result=features(db,bounds('113.0,22.0,113.3,22.3'),13)
    assert len(result['roads'])==1 and result['roads'][0][1]=='测试路'
    assert result['labels'][0][0]=='测试区'
    for value in ('113,2,110,5','nan,2,120,3','-190,20,182,25','113,22'):
        with pytest.raises(ValueError):
            bounds(value)


def test_dense_viewport_uses_bounded_in_memory_sort_for_read_only_geometry(tmp_path):
    from contextlib import closing
    import sqlite3
    from dev_map_index import Index
    from dev_map_layers import _open_layer,features

    idx=Index(tmp_path/'dense.sqlite3')
    points=[(113.1+i*.0001,23.4) for i in range(24)]
    for i in range(12510):
        idx.record('CN',f'w{i}',points,dict(highway='secondary',name='普通街道'))
    idx.record('CN','w19999',points,dict(highway='motorway',name='优先干线'))
    idx.record('CN','n42',[(113.1,23.4)],dict(place='city',name='测试市'))
    idx.finish('fixture')
    with closing(_open_layer(idx.path)) as db:
        assert db.execute('PRAGMA temp_store').fetchone()==(2,)
        with pytest.raises(sqlite3.OperationalError):
            db.execute('DELETE FROM geometry')
        result=features(db,(112.95,23.09,113.75,23.92),11)
        assert result['labels'][0][0]=='测试市'
        assert result['roads'][0][1]=='优先干线'
        assert 1<len(result['roads'])<=12499
        assert sum(len(r[2]) for r in result['roads'])<=40000


def test_one_identity_many_addresses_and_no_false_factories():
    from dev_enterprise_map import regional_row, locate, merge_manual, correction
    row=regional_row('cn',dict(enterprise_id='one',name='示例企业',address='广东省珠海市南湾路1号',
        address_type='注册地址',sites=['广东省珠海市南湾路1号','广东省珠海市北湾路8号'],
        province='广东省',city='珠海市',company_type='商品混凝土',phone='office',source='local'))
    cache={}; calls=[]
    def search(row,address):
        calls.append(address)
        return dict(lon=113.5,lat=22.2,crs='WGS84',precision='street',verified=False)
    base=locate(row,cache,'a',search)
    assert len(calls)==len(base)==2
    assert [v['purpose'] for v in base]==['registered','listed']
    assert locate(row,cache,'a',search)==base and len(calls)==2
    locate(dict(row,contact='different'),cache,'a',search)
    assert len(calls)==2
    point=correction(row,dict(address=row['address'],purpose='registered',lat=22.11,lon=113.48,confirmed=True,crs='WGS84'))
    result=merge_manual(base,[point])
    assert len(result)==2 and result[0]['verified'] and result[0]['purpose']=='registered'
    assert len(merge_manual(base,[point,point]))==2
    for invalid in (dict(lat=191),dict(confirmed=False),dict(crs='GCJ02'),dict(purpose='factory'),dict(lon=True)):
        with pytest.raises(ValueError):
            correction(row,dict(address=row['address'],purpose='registered',lat=22.11,lon=113.48,confirmed=True,crs='WGS84')|invalid)


def test_partial_and_offline_no_match_does_not_hide_enterprise():
    from dev_enterprise_map import locate,regional_row
    r=regional_row('vn',dict(enterprise_id='v',address='Nam Định',name='Demo',address_type='企业联系地址',
                   phone='business',company_type='预制构件'))
    cache={}
    assert not locate(r,cache,'v1',lambda *_:None)
    assert not locate(r,cache,'v1',lambda *_:pytest.fail('repeated no-match search'))
    assert locate(r,cache,'v2',lambda *_:dict(lat=20.2,lon=106.1,precision='street'))
    assert not locate(dict(r,address='other'),cache,'v2',lambda *_:None)


def test_map_routes_reauthenticate_for_layers_and_manual_positions():
    from fastapi import FastAPI,HTTPException
    from fastapi.testclient import TestClient
    from dev_enterprise_map import install
    from types import SimpleNamespace
    from uuid import uuid4
    calls=[]
    def require(_):
        def guard():
            if 'allowed' not in calls:raise HTTPException(403)
        return guard
    def snapshot(retry=False):
        calls.append(retry)
        return {'total':0,'items':[]}
    app=FastAPI()
    install(app,SimpleNamespace(snapshot=snapshot),require,lambda x:x)
    with TestClient(app) as client:
        assert client.get('/v1/enterprise-map').status_code==403
        assert client.get('/v1/enterprise-map/layer?bbox=1,1,2,2&zoom=5').status_code==403
        assert client.post('/v1/enterprise-map/route',json={}).status_code==403
        calls.append('allowed')
        assert client.get('/v1/enterprise-map').json()['total']==0
        r=client.post('/v1/enterprise-map',json={'action':'retry'},headers={'idempotency-key':str(uuid4())})
        assert r.json()['status']=='completed' and r.json()['total']==0
        assert calls==['allowed',False,True]


def test_vietnam_does_not_confuse_city_names_and_subaddresses_with_street_numbers(tmp_path):
    import sqlite3
    from dev_map_index import Index
    from dev_map_match import match_address
    idx=Index(tmp_path/'roads.sqlite3')
    idx.record('VN','w12',[(105.08,10.0),(105.09,10.0)],{'name':'Rạch Giá','highway':'primary'})
    idx.record('VN','n7',[(105.08,10.0)],{'addr:housenumber':'20','addr:street':'Đường An Bình'})
    idx.finish('test')
    with sqlite3.connect(idx.path) as db:
        def match(addr):
            return match_address(db,'VN',addr+', Rạch Giá',refs={'rach gia':[(105.08,10.0)]})
        assert match('Thành phố Rạch Giá') is None
        assert match('Số 693/20 Đường An Bình') is None
        assert match('Số 20 Đường An Bình')['precision']=='address'


def test_ambiguous_local_names_use_qualified_city_for_rejection_only():
    from dev_map_match import locality
    refs={'ha noi':[(105.84,21.02),(106.02,20.47)],'city:ha noi':[(105.84,21.02)],
          'district:quan thanh xuan':[(105.82,20.99)]}
    assert locality('VN','Đường An Bình, Quận Thanh Xuân, Hà Nội',refs)==[
        ((105.82,20.99),15),((105.84,21.02),45)]
    assert locality('VN','Hà Nội',{'ha noi':refs['ha noi']})==[]


@pytest.fixture
def map_context(tmp_path):
    import sqlite3
    import shapely
    from dev_map_context import Areas
    from dev_map_index import Index
    from dev_map_places import file_for,schema
    base=Index(tmp_path/'base.sqlite3')
    base.record('CN','n1',[(114.21,22.65)],{'place':'quarter','name':'示例社区'})
    base.record('CN','n2',[(114.22,22.65)],{'place':'village','name':'同名村'})
    base.record('CN','n3',[(114.05,22.65)],{'place':'village','name':'同名村'})
    base.record('MY','w4',[(101.68,3.1),(101.69,3.1)],{'name':'Jalan Mesin 51/2','highway':'secondary'})
    base.record('MY','w5',[(101.68,3.1),(101.69,3.1)],{'name':'Jalan Mesin','highway':'secondary'})
    base.record('MY','w6',[(101.68,3.1),(101.69,3.1)],{'name':'Jalan Melaka','highway':'secondary'})
    base.finish('roads')
    with sqlite3.connect(base.path) as roads,sqlite3.connect(file_for(tmp_path,'CN')) as extra:
        schema(extra)
        for level,name,box in [(5,'深圳市',(113.8,22.4,114.55,22.8)),
                               (6,'示例区',(114.0,22.5,114.15,22.73)),
                               (8,'新港街道',(114.01,22.52,114.09,22.72)),
                               (4,'melaka',(101.9,2.2,102.3,2.5))]:
            extra.execute("INSERT INTO aliases VALUES(?,?)",(name,str(level)))
            extra.execute("INSERT INTO boundary VALUES(?,?,?)",
                          (str(level),level,shapely.to_wkb(shapely.box(*box))))
        extra.executemany("INSERT INTO places VALUES(?,?,?,?,?,'','','')",[
            ('新港街道','anchor','g99',114.06,22.63),
            ('港东','settlement','g80',114.05,22.65),
            ('示例管桩有限公司','industry','w90',114.07,22.65),
            ('kampung contoh','settlement','g01',101.68,3.10)])
        extra.commit()
        yield roads,Areas(extra)


def test_china_exact_district_disambiguates_features_and_never_becomes_the_pin(map_context):
    from dev_map_match import match_address
    db,areas=map_context
    def lookup(street):
        return match_address(db,'CN','深圳市示例区新港街道'+street,'深圳市',areas=areas)
    assert not lookup('')
    assert not lookup('示例社区')
    assert lookup('同名村')['source_id']=='n3'
    result=lookup('港东村三组')
    assert result['source_id']=='g80' and result['precision']=='locality'
    assert result['source'].startswith('GeoNames') and not result['verified']
    assert not match_address(db,'CN','深圳市港东村','深圳市',areas=areas)


def test_named_industry_requires_name_and_independent_township(map_context):
    from dev_map_match import match_address
    from dev_enterprise_map import locate
    db,areas=map_context
    row={'id':'cn:fixture','country':'cn','city':'深圳市','name':'示例管桩有限公司',
         'addressLabel':'注册地址','address':'深圳市示例区新港街道工业园'}
    def search(r,address):
        return match_address(db,'CN',address,r['city'],name=r['name'],areas=areas)
    assert search(row,'深圳市示例区') is None
    assert search(dict(row,name='示例管桩'),row['address']) is None
    result=locate(row,{},'test',search)
    assert len(result)==1 and result[0]['source_id']=='w90'
    assert result[0]['purpose']=='approximate' and not result[0]['verified']


def test_malaysia_merged_town_does_not_truncate_numbered_roads(map_context):
    from dev_map_match import match_address
    db,areas=map_context
    refs={'city:petaling jaya':[(101.68,3.11)],'kampung contoh':[(101.68,3.10)]}
    def lookup(address):
        return match_address(db,'MY',address,refs=refs,areas=areas)
    assert lookup('No 88, Jln Mesin 51/2 Petaling Jaya')['source_id']=='w4'
    assert lookup('No 22, Jalan Melaka, Petaling Jaya')['source_id']=='w6'
    assert lookup('No 22, Jalan Mesin 51/3, Petaling Jaya') is None
    assert lookup('Jalan Mesin 51/2, Petaling Jaya, Melaka') is None
    assert lookup('Jalan Mesin-Petaling Jaya') is None
    assert lookup('Kg Contoh') is None
    assert lookup('Kg Contoh Timur, Petaling Jaya') is None


def test_markets_without_auxiliary_index_keep_the_base_map(tmp_path,map_context):
    from dev_map_layers import outlines
    box=(114.04,22.60,114.11,22.69)
    assert outlines(tmp_path,'MY',box,12)==[]
    assert outlines(tmp_path,'CN',box,6)==[]
    lines=outlines(tmp_path,'CN',box,12)
    assert lines and all(114.04<=x<=114.11 and 22.60<=y<=22.69
                         for _,line in lines for x,y in line)


def test_region_polygons_are_separate_from_positions_and_bounded_to_actual_markets(tmp_path,map_context):
    from dev_map_regions import read_shapes,regions
    _,context=map_context
    available=read_shapes(context.db,'CN')
    assert [r['label'] for r in available]==['深圳市']
    assert len(available[0]['shape'][0][0])>=4
    assert not {'lat','lon','locations'}.intersection(available[0])
    assert regions(tmp_path,set())==[]
    assert not any(item['country']=='cn' for item in regions(tmp_path,{'my'}))


def test_building_name_disambiguates_only_identical_street_and_number(map_context):
    from dev_map_match import recover_destination
    db,extra=map_context
    extra.db.execute("INSERT INTO places VALUES('sample commercial tower','building','w11',103.76,1.33,'example road','71','')")
    def lookup(address):return recover_destination(db,'SG',address,extra,{})
    hit=lookup('71 Example Road #04-02 Sample Commercial Tower')
    assert hit['source_id']=='w11' and hit['precision']=='address' and not hit['verified']
    for value in ('71 Example Road','71 Another Street Sample Commercial Tower',
                  '70 Example Road Sample Commercial Tower','70/71 Example Road Sample Commercial Tower',
                  '71 Example Road Sample Commercial Tower Annex'):
        assert lookup(value) is None
    extra.db.execute("INSERT INTO places VALUES('sample commercial tower','building','w12',103.74,1.32,'example road','71','')")
    assert lookup('71 Example Road #04-02 Sample Commercial Tower') is None


@pytest.mark.skipif(sys.platform!='win32',reason='Windows DPAPI')
def test_parallel_map_and_directory_reads_share_stable_windows_types():
    import ctypes
    from concurrent.futures import ThreadPoolExecutor
    from verdantrock_leads.b2b_sources.acra.pinned_csv_evidence import _protect
    from verdantrock_leads.management.owner_runtime import _unprotect
    def run(i):
        salt=f'local-test-{i}'.encode()
        message=f'isolated-{i}'.encode()
        blob=_protect(message,salt)
        assert _unprotect(blob,salt)==message
        return (ctypes.windll.crypt32.CryptProtectData.argtypes[0],
                ctypes.windll.crypt32.CryptUnprotectData.argtypes[0])
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert len(set(pool.map(run,range(128))))==1
