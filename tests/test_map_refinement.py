"""Local-only fixtures for supplement quality, strict anchors, revalidation and edits."""
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))


def test_preserve_name_and_reference_classes_and_no_contact_fields():
    from dev_map_landmarks import variants,landmark
    src={'name':'东桥路','bridge:name':'示例大桥','old_ref':'S123;X312','ref':'Y712','name:zh':'东桥路',
         'alt_name:zh':'旧港路','email':'private@example.org','phone':'12345678'}
    tags=variants(src)
    assert tags['示例大桥']=='bridge:name' and tags['s123']=='old_ref' and tags['旧港路']=='alt_name:zh'
    assert tags['东桥路']=='name' and tags['y712']=='ref' and len(tags)==6
    items=list(landmark('CN','n28',[(113.04,22.2)],{'name':'某某中心','building':'office','addr:street':'南路',
                'addr:housenumber':'18','phone':'12345678','email':'test@example.org'}))
    assert items and '12345678' not in repr(items) and '@' not in repr(items)
    assert not list(landmark('CN','n29',[(113.04,22.2)],{'name':'test@example.org'}))
    assert not list(landmark('CN','n30',[(113.04,22.2)],{'name':'私人','access':'private'}))


def test_landmark_index_is_bound_to_the_original_region(tmp_path):
    from dev_map_landmarks import create_schema,open_bound,location,VERSION
    from dev_map_index import REV
    with sqlite3.connect(location(tmp_path,'guangdong')) as extra:
        create_schema(extra)
        extra.execute('INSERT INTO metadata VALUES(?,?,?)',(VERSION,REV,'sample'))
    assert open_bound(tmp_path,'guangdong','stale') is None
    db=open_bound(tmp_path,'guangdong','sample')
    assert db is not None
    db.close()
    with pytest.raises(ValueError):location(tmp_path,'../../../invalid')


def test_two_destinations_recheck_only_once_and_do_not_reuse_old_results(monkeypatch):
    from dev_enterprise_map import EnterpriseMap
    from dev_driving import LocalDriver
    from types import SimpleNamespace
    from threading import RLock
    from uuid import uuid4
    from verdantrock_leads.api.auth import ApiError
    calls=[]
    data=[dict(enterprise_id=str(uuid4()),name='合成企业',city='珠海市',address='测试路4号',
        address_type='注册地址',phone='fixture',company_type='预制构件') for _ in range(3)]
    service=object.__new__(EnterpriseMap)
    service.lock=RLock()
    service.authorize=lambda:({},SimpleNamespace(countries=['SG']))
    service.root=lambda scope:'local'
    service.regional=lambda cc:(calls.append(cc),{cc:data})[1]
    ids=['cn:'+r['enterprise_id'] for r in data]
    def reconcile(scope,actor,rows,*,single):
        assert single and len(rows)<=2
        for i,r in enumerate(rows):
            r['locations']=[dict(route_key=r['id'],road_level='road',crs='WGS84',lon=113.4+i/100,lat=22.2)]
        return dict(items=rows)
    service._reconcile=reconcile
    driver=LocalDriver()
    monkeypatch.setattr('dev_driving.graph',lambda *_:'tiles')
    monkeypatch.setattr(driver,'calculate',lambda *args:dict(metres=1841))
    req=dict(start=dict(id=ids[0],site=ids[0]),end=dict(id=ids[1],site=ids[1]))
    assert driver.plan(service,req)['metres']==1841
    assert calls==['cn']
    data.pop(1)
    with pytest.raises(ApiError) as bad:driver.plan(service,req)
    assert bad.value.code=='not_found' and calls==['cn','cn']
    assert service.destination_row(ids[0])['id']==ids[0]
    assert service.destination_row('cn:unknown') is None


def test_road_keys_keep_branch_numbers_and_distinguish_localities():
    from dev_map_refine import road_terms
    check=lambda cc,text:set(road_terms(cc,text))
    assert {'s286','y115'}<=check('CN','坡头镇286省道与115乡道交叉口')
    assert '金斗大桥' in check('CN','坦洲镇金斗大桥侧')
    assert '花地大道南' in check('CN','荔湾区花地大道南657号')
    assert '花地大道' not in check('CN','荔湾区花地大道南657号')
    assert not check('CN','某某工业区第3地块')
    assert 'jalan psk 10' in check('MY','Jalan PSK10, Seri Kembangan')
    assert 'jalan psk 1' not in check('MY','Jalan PSK10, Seri Kembangan')
    assert 'jalan pk 8a' in check('MY','Jalan Perindustrian Krubong 8 A, Kawasan Perindustrian Krubong')
    assert 'jalan pk 8' not in check('MY','Jalan Perindustrian Krubong 8 A, Kawasan Perindustrian Krubong')
    assert 'jalan metro pudu' in check('MY','Jalan Metro Pudu Fraser Business Park Off Jalan Tun Razak')
    assert 'jalan tun razak' not in check('MY','Jalan Metro Pudu Fraser Business Park Off Jalan Tun Razak')
    assert 'duong 3 thang 2' in check('VN','Số 06, Đường 3/2, P. Tam Thắng')
    assert 'duong 3' not in check('VN','Số 06, Đường 3/2, P. Tam Thắng')
    assert 'dt 943' in check('VN','ĐT 943, xã Vĩnh Trạch, An Giang')
    assert 'duong tran cao van' in check('VN','No.693/20, Trần Cao Vân, Đà Nẵng')
    assert not check('VN','Tổ dân phố 4, Nam Hồng Lĩnh, Hà Tĩnh')
    assert not check('VN','Ấp 1, Xã Vĩnh Lợi, An Giang')


def test_a_landmark_requires_independent_corroboration_and_a_real_road_vertex():
    from dev_map_refine import choose,Scope
    s=Scope('MY',[],[],[],{'jalan example 2'},False)
    def point(x):return (x,3.16)
    end=point(101.77)
    roads={'jalan example 2':{point(101.6):('w1',1,'name'),point(101.769):('w2',2,'name'),end:('w2',2,'name')}}
    assert choose(s,roads,[],None,False) is None
    marker=('taman industri test','place','n11',101.7701,3.16,0,'','','')
    assert choose(s,{},[marker],None,False) is None
    found=choose(s,roads,[marker],None,False)
    assert found['precision']=='street' and (found['lon'],found['lat'])==end
    assert found['verified'] is False and found['source_id']=='w2'
    twin=tuple(list(marker[:2])+['n12',101.6]+list(marker[4:]))
    assert choose(s,roads,[marker,twin],None,False) is None


def test_close_but_unconnected_roads_only_for_an_explicit_crossing():
    from dev_map_refine import Scope,choose,junction
    scope=Scope('CN',[],[],[],set(),False)
    roads={'甲路':{(113,22):('w1',1,'name')},'乙路':{(113,22.00022):('w2',2,'name')}}
    assert choose(scope,roads,[],None,False) is None
    found=choose(scope,roads,[],None,True)
    assert found['evidence']=='crossing_nearby' and 20<found['span_m']<30
    assert not found['verified'] and found['precision']=='street'
    assert junction({'甲路':roads['甲路'],'乙路':roads['甲路']}) is None
    assert junction({**roads,'乙路':{(113,22.01):('w2',2,'name')}}) is None


def test_original_manual_sites_follow_their_own_active_addresses():
    from dev_enterprise_map import applicable,binding,manual_identity,spelling,fingerprint
    r=dict(id='cn:one',country='cn',address='A 8',sites=['B 9'])
    p=dict(address='A 8');q=dict(address='B 9');added=dict(address='C 10')
    record=dict(basis=binding(r),listed=[fingerprint(spelling('B 9'))])
    assert manual_identity(r)!=manual_identity({**r,'id':'cn:two'})
    assert applicable([p,q,added],{**r,'address':'A ８','sites':[]},record)==[dict(address='A ８'),added]
    assert applicable([p,q,added],{**r,'address':'A 20'},record)==[q]
    assert applicable([p,q,added],{**r,'address':'A 20','sites':[]},record)==[]
    assert spelling('Jalan 1/22')!=spelling('Jalan 12/2')


def test_premises_require_distinct_corporate_and_geometric_evidence():
    from dev_map_landmarks import frontage
    from dev_map_index import Index
    import shapely
    # Only real local road geometry touching the site or its frontage is admissible.
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE bounds(id,x1,y1,x2,y2); CREATE TABLE geometry(id,kind,priority,ref,points);')
        from array import array
        line=array('i',[113000000,22000000,113001000,22001000]).tobytes()
        db.execute('INSERT INTO bounds VALUES(1,113,22,113.001,22.001)')
        db.execute('INSERT INTO geometry VALUES(1,"road",0,"w5",?)',(line,))
        footprint=shapely.box(113.0005,22.0005,113.0015,22.0015)
        assert not frontage(db,footprint)
        db.execute('UPDATE geometry SET priority=6')
        assert frontage(db,footprint)[0]=='w5'
        assert not frontage(db,shapely.box(113.0014,22.0014,113.002,22.002))


def test_house_range_uses_same_side_numbers_and_never_returns_an_interpolated_door():
    from dev_map_landmarks import create_schema
    from dev_map_refine import Scope,numbered_way
    with sqlite3.connect(':memory:') as db:
        create_schema(db)
        s=Scope('VN',[],[],[],{'duong minh hoa'},False)
        street={'duong minh hoa':{(106.0,11.0):('w1',2,'name'),(106.001,11.0):('w1',2,'name')}}
        text='222 Đường Minh Hòa'
        def put(house,x):
            db.execute("INSERT INTO anchors VALUES ('VN','','building','w2',?,11,0,'duong minh hoa',?,'')",(x,str(house)))
        put(212,106.0);put(227,106.002)
        assert numbered_way(db,s,street,text,None) is None
        put(228,106.002)
        location=numbered_way(db,s,street,text,None)
        assert location['lon']==106.001 and location['precision']=='street' and not location['verified']
        assert numbered_way(db,s,street,'Km 222 Đường Minh Hòa',None) is None
        put(228,106.25)
        assert numbered_way(db,s,street,text,None) is None


def test_secondary_address_requires_same_verified_company_street_and_building():
    from dev_map_refine import compatible_address
    primary='No 59-3 (3rd floor), Jalan Kg Pandan, Kg Pandan, 55100 Kg Pandan'
    other='No 59-3 (3rd floor), Jalan Kg Pandan, Kg Pandan, Kuala Lumpur'
    assert compatible_address(primary,other)
    assert not compatible_address(primary,other.replace('59-3','59-8'))
    assert not compatible_address(primary,other.replace('Jalan Kg Pandan','Jalan Kg Pandan 1'))
    assert not compatible_address(primary,other.replace('Kuala Lumpur','43100 Kuala Lumpur'))
    assert not compatible_address(primary,primary)
    assert not compatible_address(primary,'1 Jalan Utama, Kuala Lumpur')


def test_selected_cidb_addresses_preserve_the_full_view_and_other_source_must_be_active():
    from dev_cidb import malaysia_directory
    from types import SimpleNamespace
    calls=[]
    def mock(**kwargs):
        ids=kwargs.get('only_ids')
        calls.append(ids)
        return [dict(enterprise_id=i,phone='1',email='',cidb={'count':1},address=i+' second')
                for i in ['x','y'] if ids is None or i in ids]
    formal=SimpleNamespace(read=lambda:[dict(enterprise_id='x',phone='1',email='',address='primary')])
    cidb=SimpleNamespace(read=mock)
    assert len(malaysia_directory(formal,cidb,None)['items'])==2
    selected=malaysia_directory(formal,cidb,None,map_context=True,only_ids={'x'})['items']
    assert calls==[None,{'x'}] and len(selected)==1
    assert selected[0]['address']=='primary' and selected[0]['_address_context']=='x second'
    cidb.read=lambda **kwargs:[]
    assert '_address_context' not in malaysia_directory(formal,cidb,None,map_context=True,only_ids={'x'})['items'][0]


def test_recover_explicit_lane_and_date_but_never_use_the_off_road_as_destination():
    from dev_map_refine import road_terms
    assert 'lorong rejang park 22' in road_terms('MY','8a, Rejang Park Lane 22, Sibu')
    assert 'weld quay' in road_terms('MY','Wisma Hong Bee, 50-J, Weld Quay, Georgetown')
    assert 'jalan tun razak' not in road_terms('MY','Plaza, Off Jalan Tun Razak')
    assert 'ngo 342 duong khuong dinh' in road_terms('VN','61 Ngõ 342, Khương Đình - Hạ Đình, Quận Thanh Xuân')
    assert 'duong khuong dinh' not in road_terms('VN','61 Ngõ 342, Khương Đình - Hạ Đình, Quận Thanh Xuân')
    assert 'tinh lo 11' in road_terms('VN','Số 218 Tỉnh lộ 11, Xã Bình An')
    assert 'duong ho tung mau' in road_terms('VN','Số 9-19 Hồ Tùng Mậu (Lầu 5), Quận 1')
    assert 'duong ho tung mau' not in road_terms('VN','9 Hồ Tùng Mậu 2, Quận 1')


def test_malay_honorific_needs_an_independent_locality_and_vietnamese_ward_never_makes_a_pin():
    from dev_map_refine import road_terms,choose,Scope
    assert 'jalan stephen yong' in road_terms('MY','Kampung Sandong, Jalan Datuk Stephen Yong, Kuching')
    assert 'jalan stephen yong' not in road_terms('MY','Jalan Datuk Stephen Yong, Kuching')
    assert 'jalan besar' in road_terms('MY','Jal Besar, Tumpat')
    marker=('tien duong','place','n11',105.82,21.16,0,'','','')
    s=Scope('VN',[],[],[],set(),False)
    assert choose(s,{},[marker],None,False) is None
    wrong={'duong 23b':{(106,21):('w1',1,'name')}}
    assert choose(s,wrong,[marker],None,False) is None
