"""Additional public display geometry, built from already verified local OSM files.

No network, enterprise data, device locations or private tags. Separate from
the lead matcher and driving graph. Original sources and indices are read-only.
"""
from contextlib import closing
import os
from uuid import uuid4
import sqlite3
import time

from dev_map_index import REV,market,normalize
from dev_map_landmarks import INVALID,variants
from dev_map_layers import AREAS,open_geo,overlaps

VERSION='detail1'
KEYS=('building','landuse','natural','water','waterway','leisure','place','shop','office',
      'amenity','tourism','railway','entrance','barrier','industrial','aeroway','public_transport')
SIZES={'water':10,'park':11,'residential':13,'industry':13,'campus':14,'building':16}
LEVELS={'community':14,'station':14,'campus':14,'hospital':14,'park':14,'water':14,
        'industry':15,'retail':15,'hotel':15,'service':16,'gate':17,'building':17}


def classify(t):
    if t.get('access') in ('no','private') or t.get('area')=='no':return None
    use=t.get('landuse')
    amenity=t.get('amenity')
    place=t.get('place')
    if t.get('entrance') not in (None,'no','emergency','service','exit') or t.get('barrier') in ('gate','lift_gate'):
        return 'gate'
    if t.get('highway') or t.get('boundary') or place in ('city','town','district','county','state','country','village','hamlet'):return None
    if t.get('natural')=='water' or t.get('waterway')=='riverbank' or use in ('reservoir','basin'):return 'water'
    if t.get('leisure') in ('garden','park','nature_reserve','golf_course') or use in ('forest','recreation_ground','grass') or t.get('natural')=='wood':return 'park'
    if use=='residential' or place in ('neighbourhood','quarter','city_block'):return 'community'
    if use=='industrial' or t.get('industrial'):return 'industry'
    if t.get('railway') in ('station','subway_entrance','halt') or t.get('public_transport')=='station' or amenity in ('bus_station','ferry_terminal') or t.get('aeroway')=='terminal':return 'station'
    if amenity in ('school','kindergarten','university','college','library'):return 'campus'
    if amenity in ('hospital','clinic','pharmacy'):return 'hospital'
    if t.get('tourism') in ('hotel','hostel','guest_house','motel'):return 'hotel'
    if t.get('shop') or use in ('retail','commercial'):return 'retail'
    if amenity or t.get('tourism') or t.get('office'):return 'service'
    if t.get('building') not in (None,'no','ruins','construction'):return 'building'
    return None


def place_name(t):
    for k in ('name:zh-Hans','name:zh','name','name:en','official_name','loc_name'):
        s=t.get(k,'').strip()
        if 1<len(s)<=100 and s.isprintable() and not INVALID.search(s) and not s.isdecimal():return s
    return ''


def location(root,pack):
    if pack not in AREAS:raise ValueError('unrecognized market')
    return root/(pack+'-'+VERSION+'.sqlite3')


def bound(root,pack,digest):
    path=location(root,pack)
    if not path.is_file() or path.is_symlink():return None
    db=open_geo(path)
    try:
        db.execute('PRAGMA temp_store=MEMORY')
        if db.execute('SELECT * FROM metadata').fetchone()==(VERSION,REV,digest):return db
    except sqlite3.Error:pass
    db.close()
    return None


def schema(db):
    db.executescript("""
        CREATE TABLE metadata(version,base,digest);
        CREATE TABLE surfaces(id INTEGER PRIMARY KEY,kind TEXT,min_zoom INTEGER,shape BLOB);
        CREATE VIRTUAL TABLE extents USING rtree(id,l,r,b,t);
        CREATE TABLE places(id INTEGER PRIMARY KEY,cc,ref,kind,name,x REAL,y REAL,min_zoom INTEGER);
        CREATE VIRTUAL TABLE points USING rtree(id,l,r,b,t);
        CREATE TABLE names(cc TEXT,term TEXT,id INTEGER);
    """)


def populate(db,pack,source):
    import osmium
    import shapely
    factory=osmium.geom.WKBFactory()
    solids=[];bounds=[];names=[];places=[];points=[]
    polygons=[];count=0;labels=0
    def label(kind,ref,title,aliases,x,y):
        nonlocal labels
        cc=market(pack,x,y)
        if not cc or not title:return
        labels+=1
        places.append((labels,cc,ref,kind,title,round(x,6),round(y,6),LEVELS[kind]))
        points.append((labels,x,x,y,y))
        names.extend((cc,term,labels) for term in sorted(aliases))
    def flush():
        nonlocal count
        if polygons:
            shapes=shapely.from_wkb([p[0] for p in polygons],on_invalid='ignore')
            extents=shapely.bounds(shapes)
            centers=shapely.get_coordinates(shapely.point_on_surface(shapes),return_index=True)
            for (x,y),i in zip(*centers):
                raw,kind,ref,title,aliases,fill=polygons[i]
                l,b,r,t=extents[i]
                if not overlaps((l,b,r,t),AREAS[pack]):continue
                x=float(x);y=float(y)
                if not market(pack,x,y):continue
                if title:label(kind,ref,title,aliases,x,y)
                if not fill:continue
                count+=1
                solids.append((count,fill,SIZES[fill],raw))
                bounds.append((count,float(l),float(r),float(b),float(t)))
            polygons.clear()
        db.executemany('INSERT INTO surfaces VALUES(?,?,?,?)',solids)
        db.executemany('INSERT INTO extents VALUES(?,?,?,?,?)',bounds)
        db.executemany('INSERT INTO places VALUES(?,?,?,?,?,?,?,?)',places)
        db.executemany('INSERT INTO points VALUES(?,?,?,?,?)',points)
        db.executemany('INSERT INTO names VALUES(?,?,?)',names)
        for part in (solids,bounds,places,points,names):part.clear()
    stream=(osmium.FileProcessor(source).with_locations('flex_mem')
        .with_areas(osmium.filter.KeyFilter(*KEYS))
        .with_filter(osmium.filter.EntityFilter(osmium.osm.NODE|osmium.osm.AREA))
        .with_filter(osmium.filter.KeyFilter(*KEYS)))
    for obj in stream:
        tags=obj.tags
        kind=classify(tags)
        if not kind:continue
        title=place_name(tags)
        aliases={n for n,k in variants(tags).items() if 'ref' not in k} if title else set()
        if obj.is_node():
            if not title or not obj.location.valid():continue
            label(kind,'n'+str(obj.id),title,aliases,obj.location.lon,obj.location.lat)
        else:
            fill=('building' if tags.get('building') not in (None,'no','ruins','construction') else
                  'residential' if kind=='community' else kind if kind in SIZES else None)
            if not title and not fill:continue
            try:raw=bytes.fromhex(factory.create_multipolygon(obj))
            except (RuntimeError,ValueError):continue
            if len(raw)>4_000_000:continue
            polygons.append((raw,kind,('w' if obj.from_way() else 'r')+str(obj.orig_id()),title,aliases,fill))
        if len(polygons)+len(places)>=4000:flush()
    flush()
    db.execute('CREATE INDEX terms ON names(cc,term,id)')
    return count,labels


def install(assets,pack):
    import d4_workspaces as ws
    scope,_=assets.authorize()
    if (not {'regions','public_place','coordinates','labels'}<=set(scope['fields'])
            or not {'internal_basemap','local_match'}<=set(scope['actions'])):raise ValueError('map permission')
    source,digest=assets.verify_local(pack)
    root=source.parent
    with closing(open_geo(root/f'{pack}-{REV}.sqlite3')) as base:
        if base.execute('SELECT rev,digest FROM metadata').fetchone()!=(REV,digest):raise ValueError('base')
    dest=ws.safe_path(location(root,pack))
    with ws.file_lock(root/(pack+'-detail.lock')):
        if dest.exists():
            prior=bound(root,pack,digest)
            if prior is None:raise ValueError('different region release')
            prior.close()
            return
        started=time.monotonic()
        stage=ws.safe_path(root/(pack+'-'+str(uuid4())+'.building'))
        print('Preparing',pack,flush=True)
        with closing(sqlite3.connect(stage)) as db:
            db.executescript('PRAGMA journal_mode=OFF;PRAGMA synchronous=OFF;PRAGMA cache_size=-48000;PRAGMA temp_store=MEMORY;')
            schema(db)
            count,labels=populate(db,pack,source)
            if not count or not labels:raise ValueError('empty region')
            db.execute('INSERT INTO metadata VALUES(?,?,?)',(VERSION,REV,digest))
            db.commit()
            if db.execute('PRAGMA quick_check').fetchone()!=('ok',):raise ValueError('map integrity')
        if assets.authorize()[0]!=scope or assets.verify_local(pack)[1]!=digest:raise ValueError('binding changed')
        os.replace(stage,dest)
        print('Verified',pack,count,labels,dest.stat().st_size,round(time.monotonic()-started,1),flush=True)


def draw(db,box,zoom):
    """Use spatial indices before clipping; bound vertices and text per tile."""
    import shapely
    zones=[];labels=[]
    if zoom<10:return zones,labels
    pixel=360/(256*2**zoom)
    budget=22000
    # Prevent a country-sized request with a street zoom from scanning a whole pack.
    if (box[2]-box[0])*(box[3]-box[1])>(pixel*2200)**2:return zones,labels
    args=(*box,zoom)
    sql="""SELECT s.kind,s.shape FROM extents b CROSS JOIN surfaces s ON b.id=s.id
           WHERE b.r>=? AND b.t>=? AND b.l<=? AND b.b<=? AND s.min_zoom<=?
           AND (b.r-b.l)>? AND (b.t-b.b)>? LIMIT 3000"""
    for kind,raw in db.execute(sql,(*args,pixel*1.4,pixel*1.4)):
        if budget<4:break
        try:
            geom=shapely.clip_by_rect(shapely.from_wkb(raw),*box)
            if geom.is_empty:continue
            if zoom<17 or len(raw)>700:geom=geom.simplify(pixel*.7,preserve_topology=False)
            for part in shapely.get_parts(geom):
                if part.geom_type!='Polygon' or part.is_empty:continue
                count=shapely.get_num_coordinates(part)
                if count>budget:continue
                budget-=count
                rings=[[(round(x,6),round(y,6)) for x,y in ring.coords] for ring in [part.exterior,*part.interiors]]
                zones.append([kind,rings])
        except (ValueError,shapely.errors.GEOSException):continue
    if zoom>=14:
        labels=[list(row) for row in db.execute("""SELECT p.name,p.kind,p.x,p.y
             FROM points b CROSS JOIN places p ON b.id=p.id
             WHERE b.r>=? AND b.t>=? AND b.l<=? AND b.b<=? AND p.min_zoom<=?
             ORDER BY p.min_zoom,p.id LIMIT 180""",args)]
    return zones,labels


def overlay(root,pack,digest,box,zoom):
    if zoom>=10 and digest:
        try:
            db=bound(root,pack,digest)
            if db is not None:
                with closing(db):return draw(db,box,zoom)
        except (OSError,sqlite3.Error):pass
    return [],[]
