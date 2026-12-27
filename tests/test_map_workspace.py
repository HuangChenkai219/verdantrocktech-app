"""Synthetic data. No live addresses or public services."""
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
import sqlite3
import sys

import pytest
import shapely

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))


def test_search_accepts_short_city_district_and_verified_residential_not_city():
    from dev_map_landmarks import create_schema
    import dev_map_detail as detail
    from dev_visit_search import lookup,Areas
    with sqlite3.connect(':memory:') as db:
        create_schema(db)
        db.executescript("""CREATE TABLE aliases(ref,name); CREATE TABLE boundary(ref,level,wkb);
            CREATE TABLE bounds(id,x1,y1,x2,y2);
            CREATE TABLE geometry(id,label,cc,kind,x,y,ref);
            CREATE TABLE terms(feature,cc,term,kind,house,postcode);
            INSERT INTO aliases VALUES('r1','广州市'),('r2','天河区');
            INSERT INTO anchors VALUES('CN','示例花园','place','n1',113.3,23.1,0,'','',''),
              ('CN','示例花园','stop','n2',113.301,23.11,0,'','',''),
              ('CN','示例市','place','n3',113.3,23.15,0,'','','');
        """)
        db.executemany('INSERT INTO boundary VALUES(?,?,?)',[
            ('r1',5,shapely.to_wkb(shapely.box(113,22.9,113.7,23.5))),
            ('r2',6,shapely.to_wkb(shapely.box(113.22,23.06,113.5,23.3)))])
        admin=Areas(db,'CN')
        with sqlite3.connect(':memory:') as extra:
            detail.schema(extra)
            extra.executescript("""INSERT INTO places VALUES(1,'CN','n1','community','示例花园',113.3,23.1,14),
                    (2,'CN','n4','community','示例花园',113.61,23.15,14);
                INSERT INTO names VALUES('CN','示例花园',1),('CN','示例花园',2);
            """)
            for q in ('广州天河示例花园','广东省广州市天河区示例花园小区','广州 天河 示例花园'):
                rows=lookup(db,db,admin,q,extra)
                assert rows[0]['kind']=='community' and rows[0]['name']=='示例花园'
                assert '入口' in rows[0]['address']
                assert all(row['point'][0]<113.5 for row in rows)
            assert lookup(db,db,admin,'示例市',extra)==[]
            assert not lookup(db,db,admin,'示例路999号',extra)
            assert lookup(db,db,admin,'示例花园',None)[0]['kind']=='stop'


def test_layers_clip_real_geometry_and_exclude_private_features():
    import dev_map_detail as detail
    assert detail.classify({'landuse':'residential'})=='community'
    assert detail.classify({'place':'city'}) is None
    assert detail.classify({'amenity':'school','access':'private'}) is None
    assert detail.classify({'entrance':'main'})=='gate'
    assert detail.classify({'natural':'water'})=='water'
    with sqlite3.connect(':memory:') as db:
        detail.schema(db)
        db.execute("INSERT INTO surfaces VALUES(1,'building',16,?)",(shapely.to_wkb(shapely.box(1,1,4,4)),))
        db.execute("INSERT INTO extents VALUES(1,1,4,1,4)")
        db.execute("INSERT INTO places VALUES(1,'CN','w1','community','测试花园',2,2,14)")
        db.execute("INSERT INTO points VALUES(1,2,2,2,2)")
        assert detail.draw(db,(1,1,3,3),12)==([],[])
        assert detail.draw(db,(1,1,3,3),16)==([],[])  # reject a continent-sized high-zoom request
        zones,labels=detail.draw(db,(1.99,1.99,2.01,2.01),16)
        assert zones[0][0]=='building' and max(x for x,y in zones[0][1][0])<=2.01
        assert labels[0][0]=='测试花园'
        assert detail.draw(db,(5,5,6,6),18)==([],[])


def test_notebook_roundtrip_encryption_permissions_revision_and_deletion(tmp_path):
    from dev_map_book import FILE,read,save
    from verdantrock_leads.api.auth import ApiError
    actor=SimpleNamespace(role='admin',employee_id=str(uuid4()))
    scope=dict(binding=dict(owner=actor.employee_id),actions=['manual_correction','internal_basemap'])
    svc=SimpleNamespace(owner=SimpleNamespace(directory=tmp_path),authorize=lambda:(scope,actor))
    def command(rev,action,**args):
        return dict(action='notebook',command=action,revision=rev,**args)
    assert read(svc)['marks']==[] and not (tmp_path/FILE).exists()
    group=str(uuid4());mark=str(uuid4())
    save(svc,group,command(0,'layer',id=None,name='出发地点',color='blue',visible=True))
    add=command(1,'mark',id=None,point=[113.34,23.1],layer=group,name='合成小区北门')
    reply=save(svc,mark,add)
    assert save(svc,mark,add)==reply
    assert read(svc)['marks'][0]['point']==[113.34,23.1]
    assert '合成小区北门'.encode() not in (tmp_path/FILE).read_bytes()
    with pytest.raises(ApiError):save(svc,str(uuid4()),add)
    with pytest.raises(ApiError):save(svc,mark,add|dict(name='冲突'))
    with pytest.raises(ApiError):save(svc,str(uuid4()),command(2,'remove_layer',id=group))
    for invalid in [dict(point=[True,1]),dict(point=[1,91]),dict(point=[1,float('nan')]),
                    dict(url='external'),dict(layer='unknown'),dict(name=' ')]:
        with pytest.raises(ValueError):save(svc,str(uuid4()),add|dict(revision=2)|invalid)
    save(svc,str(uuid4()),add|dict(revision=2,id=mark,name='合成小区南门',layer='default'))
    save(svc,str(uuid4()),command(3,'remove_layer',id=group))
    assert read(svc)['marks'][0]['name'].endswith('南门')
    actor.role='sales'
    with pytest.raises(ApiError):read(svc)
    actor.role='admin'
    save(svc,str(uuid4()),command(4,'remove_mark',id=mark))
    assert read(svc)['marks']==[]
    scope['actions']=[]
    with pytest.raises(ApiError):read(svc)


def test_approved_view_is_not_an_arbitrary_network_client():
    from dev_global_basemap import cell,tile_url,inflate,style,metadata
    import json,gzip
    template='https://tiles.openfreemap.org/planet/20261201/{z}/{x}/{y}.pbf'
    assert tile_url(template,*cell(116.397,39.906)).startswith('https://tiles.openfreemap.org/planet/20261201/13/')
    for path in [template.replace('https','http'),template+'?secret=1',
                 template.replace('org/','org.example/'),template.replace('/20261201/','/../')]:
        with pytest.raises(ValueError):tile_url(path,1,1,1)
    for args in [(1,2,0),(1,-1,0),(15,1,1),(2,True,0),(0,0,0)]:
        with pytest.raises(ValueError):tile_url(template,*args)
    with pytest.raises(ValueError):inflate(gzip.compress(b'x'*1024),512)
    assert inflate(gzip.compress(b'packet'),50)==b'packet'
    with pytest.raises(ValueError):style(b'{"version":8,"sources":{"wrong":{"type":"vector","url":"https://invalid"}}}')
    assert metadata(json.dumps(dict(tiles=[template],maxzoom=14)).encode())==template


def test_global_tile_requires_an_explicit_unexpired_session():
    from datetime import datetime,timezone,timedelta
    from threading import RLock
    from dev_global_basemap import Trial
    from verdantrock_leads.api.auth import ApiError
    now=datetime.now(timezone.utc)
    directory=Trial.__new__(Trial)
    directory.lock=RLock()
    directory.session=None
    scope=dict(revision='fixture',daily=2,valid_until=(now+timedelta(days=1)).isoformat())
    directory.online=SimpleNamespace(authorize=lambda:(scope,None),worker=SimpleNamespace(clock=lambda:now),
        confirmed=lambda s,a:'https://tiles.openfreemap.org/planet/test/{z}/{x}/{y}.pbf',
        check=lambda s:None,usage=lambda s:0)
    key=str(uuid4())
    body=dict(action='global_tile',view='invalid',x=0,y=1,z=1)
    with pytest.raises(ApiError):directory.submit(key,body)
    with pytest.raises(ValueError):directory.submit(key,dict(action='global_open',confirmed=False))
    session=directory.submit(key,dict(action='global_open',confirmed=True))
    with pytest.raises(ApiError):directory.submit(key,body)
    body['view']=session['view']
    with pytest.raises(ValueError):directory.submit(key,dict(body,address='not permitted'))
    now+=timedelta(minutes=16)
    with pytest.raises(ApiError):directory.submit(key,body)
    directory.submit(key,dict(action='global_close',view=session['view']))
    assert directory.session is None


def test_city_aliases_are_bound_to_correct_markets():
    from dev_visit_search import Areas
    with sqlite3.connect(':memory:') as db:
        db.executescript("CREATE TABLE boundary(ref,level,wkb);CREATE TABLE aliases(ref,name);")
        db.execute("INSERT INTO boundary VALUES('r1',4,?)",(shapely.to_wkb(shapely.box(1,1,2,2)),))
        db.executemany("INSERT INTO aliases VALUES('r1',?)",[('thanh pho ho chi minh',),('ho chi minh city',)])
        viet=Areas(db,'VN')
        assert viet.split('ho chi minh cho ben thanh')[0]=='cho ben thanh'
        assert viet.split('cho ben thanh ho chi minh')[0]=='cho ben thanh'
        assert Areas(db,'SG').split('singapore 018956')==('018956',None)
