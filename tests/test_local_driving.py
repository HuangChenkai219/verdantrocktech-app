"""Offline only. Synthetic fixtures are deliberately separate from native map evidence."""
from pathlib import Path
import sys
import sqlite3
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))


def test_visit_search_limits_to_bound_map_and_does_not_expose_region_centres(tmp_path):
    from types import SimpleNamespace
    import shapely
    from dev_map_index import Index,REV
    import dev_map_landmarks as landmarks
    import dev_map_places as places
    from dev_visit_search import search,NEEDED
    from verdantrock_leads.api.auth import ApiError
    base=Index(tmp_path/f'guangdong-{REV}.sqlite3')
    base.record('CN','w1',[(113.41,22.21),(113.42,22.22)],dict(name='示例路',highway='secondary'))
    base.finish('fixture')
    with sqlite3.connect(landmarks.location(tmp_path,'guangdong')) as db:
        landmarks.create_schema(db)
        db.execute('INSERT INTO metadata VALUES(?,?,?)',(landmarks.VERSION,REV,'fixture'))
        db.execute("INSERT INTO roads VALUES('CN','示例路','name',1,1,113.41,22.21)")
        for n,(name,kind,x) in enumerate([('示例酒店','label',113.42),('示例酒店','building',113.43),
                       ('示例酒店','building',114.08),('示例市','place',113.45),
                       ('示例工业园','industry',113.46),('示例大厦','building',113.4)]):
            db.execute("INSERT INTO anchors VALUES('CN',?,?,?, ?,22.22,0,'示例路',?,'')",
                       (name,kind,'n'+str(n),x,str(n+1)))
    with sqlite3.connect(places.file_for(tmp_path,'CN')) as db:
        places.schema(db)
        db.execute('INSERT INTO metadata VALUES(?,?,?,?)',(places.VERSION,'CN','fixture','gazetteer'))
        db.execute("INSERT INTO boundary VALUES('r1',5,?)",(shapely.to_wkb(shapely.box(113.1,22,113.9,22.5)),))
        db.execute("INSERT INTO aliases VALUES('珠海市','r1')")
    scope=dict(fields=sorted(NEEDED),countries=['CN'],actions=['local_match'])
    svc=SimpleNamespace(authorize=lambda:(scope,None),root=lambda _:tmp_path)
    find=lambda word:search(svc,'cn',word)['items']
    assert len(find('珠海 酒店'))==2 and len(find('示例酒店'))==3
    assert find('示例市')==[]
    assert find('珠海市示例路2号')[0]['point']==[113.43,22.22]
    assert find('示例路99号')==[]
    assert find('示例路')[0]['kind']=='road'
    assert find('示例工业园')[0]['region']=='广东省 · 珠海市'
    assert find('示例大厦')[0]['address']=='示例路6号'
    scope['countries']=[]
    with pytest.raises(ApiError):find('酒店')


def test_road_grade_requires_an_observed_feature_and_consistent_geometry(tmp_path):
    from dev_map_index import Index
    from dev_road_matching import level
    from dev_map_context import Areas
    from dev_map_places import schema
    idx=Index(tmp_path/'test.sqlite3')
    idx.record('CN','w7',[(113.01,22.2),(113.03,22.2)],dict(name='工厂路',highway='secondary'))
    idx.finish('test')
    with sqlite3.connect(idx.path) as db,sqlite3.connect(':memory:') as aux:
        schema(aux)
        aux.execute("INSERT INTO places VALUES('示例大厦','building','w8',113.021,22.21,'','','')")
        aux.execute("INSERT INTO places VALUES('示例工业园','industry','w9',113.021,22.21,'','','')")
        places=Areas(aux)
        r=dict(country='cn',name='甲公司',address='工厂路1号示例大厦')
        p=dict(lon=113.03,lat=22.2,source='OpenStreetMap',source_id='w7',matched='工厂路',
               precision='street',crs='WGS84',verified=False,address=r['address'])
        def grade(**changes):return level(db,places,r,p|changes)
        assert grade()=='road'
        assert grade(lat=22.28) is None
        assert grade(source_id='w3') is None
        assert grade(precision='locality') is None
        assert grade(precision='place',matched='示例大厦',source_id='w8',lon=113.021,lat=22.21)=='building'
        assert grade(precision='place',matched='示例工业园',source_id='w9',lon=113.021,lat=22.21) is None
        assert grade(precision='manual',verified=True)=='verified'
        assert grade(precision='manual',verified=False) is None
        assert grade(precision='manual',crs='GCJ02',verified=True) is None


def test_multilingual_road_aliases_preserve_subroad_numbers():
    from dev_road_index import road_names, road_key
    t={'name':'主路','alt_name':'示例支路;旧厂路','ref':'G207','old_name':'老街路'}
    names=road_names('CN',t)
    assert {'主路','示例支路','旧厂路','207国道','老街路'}<=set(names)
    assert road_key('MY','JLN Industri 2/6')==road_key('MY','Jalan Industri 2/6')
    assert road_key('MY','Jalan Industri 2/6')!=road_key('MY','Jalan Industri 26')
    assert road_key('VN','Đường Nguyễn Trãi')==road_key('VN','Đ. Nguyễn Trãi')
    assert road_key('SG','Venture Ave')==road_key('SG','Venture Avenue')
    assert 'jalan' not in road_names('MY',dict(name='Jalan',highway='service'))


def test_complete_road_after_park_neighbourhood_or_local_unit():
    from dev_road_matching import parts
    assert '屏工中路' in parts('CN','珠海市香洲区南屏科技园屏工中路15号')
    assert '海棠路' in parts('CN','金湾区平沙镇连湾二队海棠路南')
    assert '工业路' not in parts('CN','广州市石楼镇天六工业路11号')
    assert '东镇大道' not in parts('CN','中山市开发区张家边东镇大道')
    assert 'jalan pjs 1 2' in parts('MY','Jln PJS 1/2, Taman Petaling Utama, Jalan Klang Lama')
    assert 'jalan klang lama' not in parts('MY','Jln PJS 1/2, Taman Petaling Utama, Jalan Klang Lama')
    assert 'jalan puchong' not in parts('MY','Jln OP 1/6, Off Jalan Puchong')
    assert 'jalan op 1 6' in parts('MY','Jln OP 1/6, Off Jalan Puchong')
    assert 'jalan tangga' not in parts('MY','Off Jalan Tangga')
    assert 'jalan kampung pandan' in parts('MY','Jln Kg Pandan, Kg Pandan')
    assert '裕豪新村四大街' in parts('CN','中山市古镇七坊裕豪新村四大街27号')
    assert 'duong tran cao van' in parts('VN','No. 693/20 Trần Cao Vân, Đà Nẵng')
    assert 'quoc lo 3' in parts('VN','Km 14, Quốc lộ số 3, Hà Nội')
    assert not parts('VN','Tổ 6, khu phố Bãi Vòng, đặc khu Phú Quốc')


def test_road_detail_requires_current_pack_and_in_view_ramps(tmp_path):
    from dev_map_layers import layer
    from dev_map_index import Index
    from dev_road_index import REV,VERSION,index_path
    (tmp_path/'land.geojson').write_text('{"features":[]}')
    idx=Index(tmp_path/('guangdong-'+REV+'.sqlite3'))
    idx.record('CN','w7',[(113.01,22.2),(113.03,22.2)],dict(name='工厂路',highway='service'))
    idx.finish('sample')
    with sqlite3.connect(idx.path) as db,sqlite3.connect(index_path(tmp_path,'guangdong')) as ext:
        ext.executescript("""CREATE TABLE metadata(version,base,digest);
            CREATE TABLE connections(id INTEGER PRIMARY KEY,rank,name,points);
            CREATE VIRTUAL TABLE extents USING rtree(id,left,right,bottom,top);
            INSERT INTO extents VALUES (1,113,113.1,22.1,22.3),(2,115,115.2,22.0,22.1);""")
        ext.execute('INSERT INTO metadata VALUES(?,?,?)',(VERSION,REV,'stale'))
        raw=db.execute('SELECT points FROM geometry').fetchone()[0]
        ext.executemany('INSERT INTO connections VALUES(?,?,?,?)',[(1,0,'工业匝道',raw),(2,1,'外部匝道',raw)])
        ext.commit()
        def visible(zoom):
            return {r[1] for r in layer(tmp_path,(113,22.1,113.1,22.3),zoom)['roads']}
        assert visible(15)=={'工厂路'}
        ext.execute("UPDATE metadata SET digest='sample'")
        ext.commit()
        assert visible(15)=={'工业匝道','工厂路'}
        assert not visible(9)


def test_build_executable_and_graph_must_be_local_and_digest_bound(tmp_path):
    import json
    from dev_drive_graph import graph_path, ready, settings, VERSION
    digest='a'*64
    root=graph_path(tmp_path,'guangdong',digest)
    assert not ready(tmp_path,'guangdong',digest)
    assert not ready(tmp_path,'guangdong','no approved graph revision')
    with pytest.raises(ValueError):graph_path(tmp_path,'../escape',digest)
    with pytest.raises(ValueError):graph_path(tmp_path,'malaysia','../x')
    (root/'tiles').mkdir(parents=True)
    (root/'tiles/test.gph').write_bytes(b'fixture')
    (root/'ready.json').write_text(json.dumps(dict(version=VERSION,pack='guangdong',
                                                   digest=digest,tile_count=1,sample_tile='test.gph')))
    assert ready(tmp_path,'guangdong',digest)==root
    assert not ready(tmp_path,'guangdong','b'*64)
    config=settings(root)
    assert config['mjolnir']['tile_dir']==(root/'tiles').as_posix()
    assert not config['mjolnir'].get('tile_url')
    assert not config['mjolnir']['tile_extract']
    assert config['mjolnir']['include_driving'] and not config['mjolnir']['include_construction']
    assert not config['mjolnir']['lru_mem_cache_hard_control']
    assert not config['mjolnir']['use_lru_mem_cache']
    assert not config['statsd'].get('host')
    (root/'ready.json').write_text('broken')
    assert not ready(tmp_path,'guangdong',digest)


def test_road_parts_recover_combined_addresses_but_not_parent_roads():
    from dev_road_matching import parts
    assert '南湾大道' in parts('CN','珠海市香洲区南湾大道99号')
    assert '广贤路' in parts('CN','深圳市坪地街道年丰社区广贤路20号')
    assert '东二巷' in parts('CN','示例市南中路东二巷20号')
    assert '207国道' in parts('CN','广东省湛江市207国道西侧')
    assert 'jalan 51a 219' in parts('MY','No 3 JLN 51A/219, Petaling Jaya')
    assert 'jalan 51a' not in parts('MY','No 3 JLN 51A/219, Petaling Jaya')
    assert 'jalan mesin' not in parts('MY','Jalan Mesin-Utara, Ipoh')
    assert 'nguyen trai' in parts('VN','Tầng 2, số 135 Nguyễn Trãi, Hà Nội')
    assert 'rach gia' not in parts('VN','Thành phố Rạch Giá')
    assert 'jln' not in parts('MY','Kampung Taman')


def test_no_road_substitution_for_region_and_no_weak_downgrade():
    from dev_road_matching import better_point
    old=dict(precision='address',verified=False,lon=113.03,lat=22.22)
    inferred=dict(precision='street',verified=False,lon=113.031,lat=22.21)
    assert better_point(old,inferred) is old
    assert better_point(dict(old,verified=True),inferred)['verified']
    assert better_point(None,inferred)==inferred
    assert better_point(inferred,dict(old,precision='locality')) is inferred
    assert better_point(dict(old,precision='locality'),dict(inferred,lon=114.13))['precision']=='locality'


def test_intersection_and_site_anchors_choose_real_vertices_only(tmp_path):
    from dev_road_matching import match_segment,level
    from dev_map_index import Index
    from dev_map_places import schema
    from dev_map_context import Areas
    import shapely
    base=Index(tmp_path/'zh.sqlite3')
    base.record('CN','w9',[(113.41,22.2),(113.45,22.2),(113.50,22.2)],
                dict(highway='primary',name='示例省道'))
    base.record('CN','w10',[(113.46,22.16),(113.45,22.2),(113.43,22.24)],
                dict(highway='primary',name='海岸路'))
    base.finish('fixture')
    with sqlite3.connect(base.path) as db,sqlite3.connect(':memory:') as side,sqlite3.connect(':memory:') as aux:
        schema(aux)
        aux.execute("INSERT INTO boundary VALUES('r1',5,?)",(shapely.to_wkb(shapely.box(113.3,22.1,113.7,22.4)),))
        aux.execute("INSERT INTO aliases VALUES('珠海市','r1')")
        areas=Areas(aux)
        side.executescript("""CREATE TABLE names(cc TEXT,term TEXT,gid INTEGER,attribute TEXT);
          INSERT INTO names VALUES('CN','245省道',1,'ref'),('CN','海岸路',2,'name');""")
        r=dict(id='cn:a',name='示例',city='珠海市',country='cn',address='珠海市245省道与海岸路交叉口')
        cross=match_segment(db,side,areas,{},r,r['address'],None)
        assert (cross['lon'],cross['lat'])==(113.45,22.2)
        assert level(db,areas,r,cross)=='road' and not cross['verified']
        assert match_segment(db,side,areas,{},r,'珠海市245省道',None) is None
        assert match_segment(db,side,areas,{},r,'珠海市示例工业园',None) is None
        park=dict(lon=113.451,lat=22.201,precision='place',source_id='w11')
        near=match_segment(db,side,areas,{},r,'珠海市示例工业园245省道',park)
        assert near['precision']=='street' and near['lon']==113.45
        assert near['evidence']=='site_road'


def encode_for_test(points):
    result=[]
    last=[0,0]
    for xy in points:
        for i,n in enumerate(reversed(xy)):
            current=round(n*1_000_000)
            delta=current-last[i];last[i]=current
            value=delta*2 if delta>=0 else -delta*2-1
            while value>31:
                result.append(chr(63+32+(value&31)))
                value>>=5
            result.append(chr(value+63))
    return ''.join(result)


def test_native_directions_keep_every_vertex_and_correct_units():
    from dev_driving import decode_shape, directions
    from verdantrock_leads.api.auth import ApiError
    points=[[113.32,22.54],[113.321,22.54],[113.321,22.539]]
    line=encode_for_test(points)
    assert decode_shape(line)==points
    m=[dict(type=1,instruction='向东行驶',length=.103,time=15.2,begin_shape_index=0,end_shape_index=1),
       dict(type=10,instruction='右转',street_names=['示例路'],length=.111,time=16,begin_shape_index=1,end_shape_index=2),
       dict(type=4,instruction='到达',length=0,time=0,begin_shape_index=2,end_shape_index=2)]
    trip=dict(status=0,units='kilometers',summary=dict(length=.214,time=31.2),
              legs=[dict(shape=line,maneuvers=m)])
    value=directions(trip,points[0],points[-1])
    assert value['geometry']==points and value['metres']==214 and value['seconds']==31
    assert value['steps'][1]['from_index']==1 and value['steps'][1]['roads']==['示例路']
    assert value['offsets']==[0,0]
    for invalid in (dict(status=1),dict(legs=[]),dict(units='miles'),
                    dict(summary=dict(length=3.99,time=10)),
                    dict(legs=[dict(shape=line,maneuvers=[])]),
                    dict(legs=[dict(shape=line[:-1],maneuvers=m)])):
        with pytest.raises(ApiError):directions(trip|invalid,points[0],points[-1])
    with pytest.raises(ApiError):directions(trip,[113.33,22.54],points[-1])


def test_endpoint_rechecks_current_identity_and_never_snaps_a_region():
    from dev_driving import endpoint
    from verdantrock_leads.api.auth import ApiError
    from types import SimpleNamespace
    p=dict(lon=113.3,lat=22.2,precision='street',crs='WGS84',road_level='road',route_key='one')
    service=SimpleNamespace(destination_row=lambda k:dict(id=k,locations=[p],country='cn') if k=='ok' else None)
    assert endpoint(service,dict(id='ok',site='one'))==('guangdong',[113.3,22.2])
    assert endpoint(service,dict(point=[103.75,1.3]))==('malaysia',[103.75,1.3])
    for value in (dict(id='old',site='one'),dict(id='ok',site='gone'),dict(id='ok',site='one',point=[113,22]),
                  dict(point=[float('nan'),23]),dict(point=[22,113]),dict(point=[True,False]),
                  dict(point=[103.8,1.28],url='x'),dict(point=[116.4,39.9])):
        with pytest.raises(ApiError):endpoint(service,value)
    p['road_level']=None
    with pytest.raises(ApiError):endpoint(service,dict(id='ok',site='one'))
