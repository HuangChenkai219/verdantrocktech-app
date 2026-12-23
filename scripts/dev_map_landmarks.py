"""Small local lookup for address anchors and public names absent from the road index.

Only the authorized OSM region is read. No formal enterprise data goes into
these tables. Road geometry remains in geo3. A raw name hit, by itself, is
never a point suitable for routing.
"""
from contextlib import closing
import os
import re
import sqlite3
import time
from uuid import uuid4

from dev_map_index import REV,market,normalize
from dev_map_layers import AREAS,open_geo,coordinates

VERSION='anchor1'
FIELDS=('name','name:zh-Hans','name:zh','name:ms','name:vi','name:en','official_name',
        'loc_name','alt_name','old_name','short_name','bridge:name','tunnel:name',
        'street:name','alt_name:zh','old_name:zh','name:zh-Hant','ref','old_ref','int_ref','nat_ref')
INVALID=re.compile(r'@|https?://|\+?\d[\d -]{8,}\d',re.I)
STREET_TAGS=('addr:street','addr:housenumber','addr:place','addr:full')


def variants(tags):
    out={}
    for field in FIELDS:
        raw=tags.get(field)
        if not raw or len(raw)>400 or INVALID.search(raw):continue
        for item in re.split('[;；]',raw):
            key=normalize(item)
            if 2<=len(key)<=100 and not key.isdecimal():out.setdefault(key,field)
    return out


def location(root,pack):
    if pack not in AREAS:raise ValueError('market')
    return root/(pack+'-'+VERSION+'.sqlite3')


def open_bound(root,pack,digest):
    path=location(root,pack)
    if path.is_file() and not path.is_symlink():
        db=open_geo(path)
        try:
            if db.execute('SELECT * FROM metadata').fetchone()==(VERSION,REV,digest):return db
        except sqlite3.Error:
            pass
        db.close()
    return None


def create_schema(db):
    db.executescript("""
      CREATE TABLE metadata(version,base,digest);
      CREATE TABLE roads(cc,term,field,gid,way,x,y);
      CREATE TABLE anchors(cc,term,kind,ref,x,y,span,street,house,postcode);
    """)


def landmark(cc,ref,pts,tags):
    """Keep feature precision: centres of settlements never become destinations."""
    if not pts or tags.get('access') in ('private','no'):return
    street=normalize(tags.get('addr:street'))
    house=normalize(tags.get('addr:housenumber'))
    if not street and not house and not tags.get('name') and not tags.get('name:zh'):return
    if len(street)>100 or len(house)>25 or INVALID.search(street+house):return
    code=tags.get('addr:postcode','')
    if not re.fullmatch(r'\d{4,6}',code):code=''
    terms={name for name,field in variants(tags).items() if 'ref' not in field}
    if not terms:
        if not street or not house:return
        terms={''}
    if tags.get('highway') in ('bus_stop','motorway_junction') or tags.get('public_transport'):
        kind='stop'
    elif tags.get('building') and tags.get('building')!='no':
        kind='building'
    elif tags.get('landuse')=='industrial' or tags.get('industrial') or tags.get('man_made')=='works':
        kind='industry'
    elif tags.get('place'):kind='place'
    elif tags.get('entrance'):kind='entrance'
    elif tags.get('amenity') or tags.get('office') or tags.get('shop'):kind='poi'
    else:kind='label'
    if len(pts)==1:
        x,y=pts[0];span=0
    else:
        import shapely
        if len(pts)<4 or pts[0]!=pts[-1] or len(pts)>8000:return
        poly=shapely.Polygon(pts)
        if poly.is_empty or not poly.is_valid:return
        pt=poly.representative_point()
        x,y=pt.x,pt.y
        west,south,east,north=poly.bounds
        span=round(111320*((east-west)**2+(north-south)**2)**.5)
    for name in sorted(terms):
        yield cc,name,kind,ref,round(x,6),round(y,6),span,street,house,code


def build(assets,pack):
    import osmium
    import d4_workspaces as ws
    scope,_=assets.authorize()
    if not {'labels','roads','coordinates','address','public_place'}<=set(scope['fields']) or not {
            'local_match','internal_basemap'}<=set(scope['actions']):raise ValueError('map permission')
    source,digest=assets.verify_local(pack)
    root=source.parent
    target=ws.safe_path(location(root,pack))
    with ws.file_lock(root/(pack+'-anchors.lock')):
        if target.exists():
            old=open_bound(root,pack,digest)
            if old is None:raise ValueError('different region release')
            old.close()
            return
        started=time.monotonic()
        with closing(open_geo(root/(pack+'-'+REV+'.sqlite3'))) as base:
            if base.execute('SELECT rev,digest FROM metadata').fetchone()!=(REV,digest):
                raise ValueError('unbound base')
            roads={int(ref[1:]):gid for gid,ref in base.execute("SELECT id,ref FROM geometry WHERE kind='road'")}
        stage=ws.safe_path(root/(pack+'-'+str(uuid4())+'.building'))
        print('indexing',pack,flush=True)
        with closing(sqlite3.connect(stage)) as db:
            db.executescript('PRAGMA journal_mode=OFF;PRAGMA synchronous=OFF;PRAGMA cache_size=-48000;')
            create_schema(db)
            ways=[];places=[]
            def flush():
                db.executemany('INSERT INTO roads VALUES(?,?,?,?,?,?,?)',ways)
                db.executemany('INSERT INTO anchors VALUES(?,?,?,?,?,?,?,?,?,?)',places)
                ways.clear();places.clear()
            stream=osmium.FileProcessor(source,osmium.osm.NODE|osmium.osm.WAY).with_locations('flex_mem')
            for obj in stream.with_filter(osmium.filter.KeyFilter(*FIELDS,*STREET_TAGS)):
                if obj.is_way():
                    if len(obj.nodes)<2:continue
                    first=obj.nodes[0]
                    if not first.location.valid():continue
                    cc=market(pack,first.lon,first.lat)
                else:
                    if not obj.location.valid():continue
                    cc=market(pack,obj.location.lon,obj.location.lat)
                if not cc:continue
                tags={t.k:t.v for t in obj.tags if t.k in ALLOWED}
                if obj.is_way() and tags.get('highway'):
                    gid=roads.get(obj.id)
                    if tags.get('access') in ('private','no') or tags.get('motor_vehicle') in ('private','no'):
                        gid=None
                    for key,field in variants(tags).items():
                        ways.append((cc,key,field,gid,obj.id,first.lon,first.lat))
                else:
                    if obj.is_way() and not obj.is_closed():continue
                    pts=[(obj.location.lon,obj.location.lat)] if obj.is_node() else [
                        (n.lon,n.lat) for n in obj.nodes if n.location.valid()]
                    if obj.is_way() and len(pts)!=len(obj.nodes):continue
                    places.extend(landmark(cc,obj.type_str()+str(obj.id),pts,tags))
                if len(ways)+len(places)>3500:flush()
            flush()
            print('sorting',pack,round(time.monotonic()-started),flush=True)
            db.executescript("""
                CREATE INDEX road_term ON roads(cc,term);
                CREATE INDEX anchor_term ON anchors(cc,term);
                CREATE INDEX address_road ON anchors(cc,street,house) WHERE street!='';
                CREATE INDEX anchor_ref ON anchors(ref);
            """)
            db.execute('INSERT INTO metadata VALUES(?,?,?)',(VERSION,REV,digest))
            db.commit()
            counts=[db.execute('SELECT count(*) FROM '+k).fetchone()[0] for k in ('roads','anchors')]
        if assets.authorize()[0]!=scope or assets.verify_local(pack)[1]!=digest:raise ValueError('map grant changed')
        os.replace(stage,target)
        print('installed',pack,counts,target.stat().st_size,round(time.monotonic()-started,2),flush=True)


def frontage(db,polygon):
    """A spatial relation only. Never infer a vehicle entrance or move a marker to a street."""
    import shapely
    west,south,east,north=polygon.bounds
    found=[]
    for ref,blob in db.execute("""SELECT g.ref,g.points FROM bounds b CROSS JOIN geometry g ON g.id=b.id
        WHERE b.x2>=? AND b.y2>=? AND b.x1<=? AND b.y1<=? AND g.kind='road' AND g.priority BETWEEN 3 AND 6""",
        (west-.00022,south-.00022,east+.00022,north+.00022)):
        distance=shapely.LineString(coordinates(blob)).distance(polygon)*111320
        if distance<=20:found.append((distance,ref))
    if not found:return None
    distance,ref=min(found)
    return ref,round(distance,2)


def premises(assets):
    """Geography-only layer for named corporate land parcels in Guangdong."""
    import osmium
    import shapely
    import d4_workspaces as ws
    pack='guangdong'
    scope,_=assets.authorize()
    if not {'local_match','internal_basemap'}<=set(scope['actions']):raise ValueError('map permission')
    source,digest=assets.verify_local(pack)
    root=source.parent
    target=ws.safe_path(root/'guangdong-frontage1.sqlite3')
    index=open_bound(root,pack,digest)
    if index is None:raise ValueError('missing Guangdong address index')
    with closing(index) as labels,ws.file_lock(root/'guangdong-anchors.lock'):
        if target.exists():
            with closing(open_geo(target)) as db:
                if db.execute('SELECT * FROM metadata').fetchone()!=(VERSION,REV,digest):raise ValueError('changed map')
            return
        ways={int(ref[1:]) for ref, in labels.execute("""SELECT DISTINCT ref FROM anchors WHERE cc='CN'
            AND ref LIKE 'w%' AND kind IN ('building','industry') AND span BETWEEN 1 AND 500
            AND length(term)>7 AND (term LIKE '%有限公司' OR term LIKE '%厂' OR term LIKE '%分公司')""")}
        entries=[]
        with closing(open_geo(root/f'{pack}-{REV}.sqlite3')) as db:
            if db.execute('SELECT rev,digest FROM metadata').fetchone()!=(REV,digest):raise ValueError('base')
            stream=osmium.FileProcessor(source,osmium.osm.NODE|osmium.osm.WAY).with_locations('flex_mem')
            for way in stream.with_filter(osmium.filter.IdFilter(list(ways))):
                if not way.is_way() or not way.is_closed():continue
                pts=[(p.lon,p.lat) for p in way.nodes if p.location.valid()]
                if len(pts)!=len(way.nodes) or len(pts)<4:continue
                polygon=shapely.Polygon(pts)
                if polygon.is_empty or not polygon.is_valid:continue
                street=frontage(db,polygon)
                if street:entries.append(('w'+str(way.id),*street))
        stage=ws.safe_path(root/('frontage-'+str(uuid4())+'.building'))
        with closing(sqlite3.connect(stage)) as db:
            db.executescript("""CREATE TABLE metadata(version,base,digest);
                CREATE TABLE frontage(ref PRIMARY KEY,road,metres);""")
            db.executemany("INSERT INTO frontage VALUES(?,?,?)",entries)
            db.execute("INSERT INTO metadata VALUES(?,?,?)",(VERSION,REV,digest))
            db.commit()
        if assets.authorize()[0]!=scope:raise ValueError('changed scope')
        os.replace(stage,target)
        print('Guangdong named premises',len(ways),len(entries),flush=True)


ALLOWED=set(FIELDS+STREET_TAGS+('highway','public_transport','access','motor_vehicle',
        'building','landuse','industrial','man_made','place','entrance','amenity','office','shop','addr:postcode'))


if __name__=='__main__':
    import sys
    from dev_map_assets import instance
    service=instance()
    for region in sys.argv[1:]:build(service,region)
    if 'guangdong' in sys.argv[1:]:premises(service)
