"""Private vector layer reader. Browser gets only in-view geometry, never remote tile URLs."""
from array import array
from contextlib import closing
from functools import lru_cache
import math
import sqlite3

import shapely
from shapely.geometry import shape,mapping
from dev_map_index import SCALE,REV

AREAS={'guangdong':(109.4,20.0,117.4,25.6),'malaysia':(99.4,.7,119.8,7.65),
       'vietnam':(101.9,8.,109.8,23.6)}
PACK={'CN':'guangdong','MY':'malaysia','SG':'malaysia','VN':'vietnam'}


def bounds(raw):
    west,south,east,north=map(float,raw.split(','))
    if not -180<=west<east<=180 or not -90<=south<north<=90:
        raise ValueError('invalid bounds')
    return (west,south,east,north)


def open_geo(path):
    return sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True,timeout=3)


def _open_layer(path):
    # Dense views can spill SQLite's sorter to an unavailable Windows temp
    # directory. Keep the bounded viewport selection on this connection only.
    db=open_geo(path)
    try:
        db.execute('PRAGMA temp_store=MEMORY')
        return db
    except sqlite3.Error:
        db.close()
        raise


def overlaps(a,b):
    return a[0]<b[2] and a[2]>b[0] and a[1]<b[3] and a[3]>b[1]


def coordinates(binary):
    xy=array('i')
    xy.frombytes(binary)
    return [(x/SCALE,y/SCALE) for x,y in zip(xy[::2],xy[1::2])]


def display_line(points,spacing):
    # Radial-distance simplification on a subpixel scale. Retain both endpoints
    # for adjoining ways. The routing and matching indices are never changed.
    if len(points)<4:return points
    out=[points[0]]
    x,y=points[0]
    squared=spacing*spacing
    for a,b in points[1:-1]:
        if (a-x)*(a-x)+(b-y)*(b-y)>=squared:
            out.append((a,b))
            x,y=a,b
    if out[-1]!=points[-1] or len(out)==1:out.append(points[-1])
    return out


def features(db,box,zoom,*,general=False):
    west,south,east,north=box
    labels=[]
    roads=[]
    budget=14000 if zoom<=12 else 28000 if zoom==13 else 40000
    road_rank=0 if zoom<=6 else 1 if zoom<=8 else 2 if zoom<=10 else 3 if zoom<=12 else 5 if zoom<=13 else 7
    name_rank=0 if zoom<=7 else 2 if zoom<=9 else 5 if zoom<=11 else 7 if zoom<=13 else 9
    # Sort only row IDs by display priority. Read the large point arrays
    # afterwards, in order. Subpixel bends do not need individual GEOS objects.
    q="""SELECT g.kind,g.priority,g.label,g.x,g.y,g.points FROM (
            SELECT f.id FROM bounds b CROSS JOIN geometry f ON b.id=f.id
            WHERE b.x2>=? AND b.y2>=? AND b.x1<=? AND b.y1<=? AND
            ((f.kind='road' AND f.priority<=?) OR (f.kind IN ('label','poi') AND f.priority<=?))
            ORDER BY CASE WHEN f.kind='road' THEN 12+f.priority ELSE f.priority END,f.id LIMIT 12500
        ) picked CROSS JOIN geometry g ON g.id=picked.id"""
    for kind,priority,label,x,y,blob in db.execute(q,(*box,road_rank,name_rank)):
        if kind!='road':
            if len(labels)<950 and west<=x<=east and south<=y<=north:
                labels.append([label,priority,round(x,6),round(y,6)])
            continue
        if budget<=0:break
        pts=coordinates(blob)
        if len(pts)<2:continue
        if zoom<=12 and not general and len(pts)>5:
            pts=display_line(pts,.62*360/(256*2**zoom))
        if len(pts)>budget:continue
        budget-=len(pts)
        roads.append([priority,label if zoom>=11 else '',pts])
    return dict(roads=roads,labels=labels)


def ramps(root,pack,box,zoom):
    """The geo3 store omits *_link. Only overlay ramps from the same region release."""
    from dev_road_index import index_path, VERSION
    path=index_path(root,pack)
    if zoom<10 or not path.is_file() or path.is_symlink():return []
    with closing(open_geo(root/(pack+'-'+REV+'.sqlite3'))) as base,closing(_open_layer(path)) as db:
        meta=base.execute('SELECT rev,digest FROM metadata').fetchone()
        if db.execute('SELECT * FROM metadata').fetchone()!=(VERSION,*meta):return []
        result=[]
        budget=9000
        for rank,name,blob in db.execute("""SELECT c.rank,c.name,c.points FROM (
                SELECT f.id FROM extents e CROSS JOIN connections f ON f.id=e.id
                WHERE e.right>=? AND e.top>=? AND e.left<=? AND e.bottom<=? AND f.rank<=?
                ORDER BY f.rank,f.id LIMIT 2500
            ) picked CROSS JOIN connections c ON c.id=picked.id""",
                (*box,2 if zoom<12 else 4)):
            pts=coordinates(blob)
            if zoom<13 and len(pts)>4:
                pts=display_line(pts,.5*360/(256*2**zoom))
            if len(pts)>budget:break
            budget-=len(pts)
            result.append([rank+1,name if zoom>=13 else '',pts])
        return result


@lru_cache(maxsize=1)
def land(path,stamp):
    raw=path.read_bytes()
    try:features=shapely.from_geojson(raw)
    except shapely.errors.GEOSException:
        import json
        if json.loads(raw)=={'features':[]}:return []
        raise
    geom=[]
    for feature in shapely.get_parts(features):
        for polygon in shapely.get_parts(feature):
            if overlaps(polygon.bounds,(78,-13,140,40)):
                geom.append((polygon.bounds,polygon))
    return geom


def land_shapes(path,box,zoom):
    resolution=0.65*360/(256*2**zoom)
    output=[]
    stat=path.stat()
    for extent,polygon in land(path,(stat.st_ino,stat.st_size,stat.st_mtime_ns)):
        if not overlaps(box,extent):continue
        part=shapely.clip_by_rect(polygon,*box)
        if part.is_empty:continue
        simplified=shapely.simplify(part,resolution,preserve_topology=False)
        for area in shapely.get_parts(simplified):
            if area.geom_type=='Polygon' and not area.is_empty:
                output.append(mapping(area)['coordinates'])
    return output


@lru_cache(maxsize=4)
def _limits(path,stamp):
    with closing(open_geo(path)) as db:
        outlines=[]
        # Keep large WKB geometries out of SQLite's temporary-file sorter.
        for level,raw in db.execute("SELECT level,wkb FROM boundary WHERE level<=8"):
            area=shapely.from_wkb(raw)
            if area.geom_type not in ('Polygon','MultiPolygon'):continue
            outlines.append((level,area.bounds,area.boundary))
    return sorted(outlines,key=lambda row:row[0])


def outlines(root,cc,box,zoom):
    """Show public boundaries only at appropriate scales, clipped before transmission."""
    from dev_map_places import file_for
    if zoom<7:return []
    path=file_for(root,cc)
    if not path.is_file() or path.is_symlink():return []
    level_cap=5 if zoom<=8 else 6 if zoom<=10 else 8
    result=[]
    remaining=6500
    tolerance=.75*360/(256*2**zoom)
    stat=path.stat()
    for level,extent,lines in _limits(path,(stat.st_ino,stat.st_size,stat.st_mtime_ns)):
        if level>level_cap or not overlaps(box,extent):continue
        cut=shapely.clip_by_rect(lines,*box)
        if cut.is_empty:continue
        for part in shapely.get_parts(shapely.simplify(cut,tolerance,preserve_topology=False)):
            if part.geom_type!='LineString' or part.length<2*tolerance:continue
            if len(part.coords)>remaining:return result
            result.append([level,[(round(x,6),round(y,6)) for x,y in part.coords]])
            remaining-=len(part.coords)
    return result


def layer(root,box,zoom):
    # Only geographic data, after service.authorize(). Never cache business pins,
    # route selections, error responses or the result of a permission check.
    version=[]
    for path in root.iterdir():
        if path.name=='land.geojson' or path.suffix=='.sqlite3':
            stat=path.stat()
            version.append((path.name,stat.st_mtime_ns,stat.st_size,stat.st_ino))
    return _scene(root,tuple(sorted(version)),tuple(box),zoom)


@lru_cache(maxsize=16)
def _scene(root,version,box,zoom):
    result=dict(land=[],roads=[],labels=[],packs=[],outlines=[],zones=[],landmarks=[])
    if not 2<=zoom<=20:
        raise ValueError('invalid zoom')
    coast=root/'land.geojson'
    if not coast.is_file():
        raise FileNotFoundError('land')
    result['land']=land_shapes(coast,box,zoom)
    for pack,rect in AREAS.items():
        if not overlaps(rect,box):continue
        path=root/(pack+'-'+REV+'.sqlite3')
        if not path.is_file():continue
        low=root/(pack+'-low-'+REV+'.sqlite3')
        general=zoom<=11 and low.is_file()
        with closing(_open_layer(low if general else path)) as db:
            page=features(db,box,zoom,general=general)
            if zoom>=10:
                from dev_map_detail import overlay
                meta=db.execute('SELECT rev,digest FROM metadata').fetchone()
                if meta and meta[0]==REV:
                    zones,places=overlay(root,pack,meta[1],box,zoom)
                    result['zones'].extend(zones)
                    result['landmarks'].extend(places)
        result['packs'].append(pack)
        result['roads'].extend(page['roads'])
        if not general:result['roads'].extend(ramps(root,pack,box,zoom))
        result['labels'].extend(page['labels'])
        if pack in ('guangdong','malaysia'):
            result['outlines'].extend(outlines(root,'CN' if pack=='guangdong' else 'MY',box,zoom))
    for c,pack in PACK.items():
        gaz=root/('names_'+c+'-'+REV+'.sqlite3')
        if not gaz.is_file() or not overlaps(AREAS[pack],box):continue
        with closing(_open_layer(gaz)) as db:
            result['labels'].extend(features(db,box,min(zoom,10))['labels'])
    return result


def overview(assets,pack):
    """Merge contiguous primary lines for low zoom. Full detail stays in the original index."""
    from dev_map_index import Index
    from uuid import uuid4
    from os import replace
    path,digest=assets.verify_local(pack)
    root=path.parent
    dest=root/(pack+'-low-'+REV+'.sqlite3')
    if dest.is_file():return
    temp=root/(str(uuid4())+'.building')
    output=Index(temp)
    with closing(open_geo(root/(pack+'-'+REV+'.sqlite3'))) as db:
        for cc,ref,prio,name,x,y in db.execute("SELECT cc,ref,priority,label,x,y FROM geometry WHERE kind='label' AND priority<=5"):
            output.record(cc,ref,[(x,y)],{'place':'city' if prio==0 else 'town' if prio<=2 else 'district','name':name})
        for rank,highway in enumerate(['motorway','trunk','primary']):
            segments=[coordinates(row[0]) for row in db.execute(
                "SELECT points FROM geometry WHERE kind='road' AND priority=?",(rank,))]
            if not segments:continue
            lines=shapely.line_merge(shapely.MultiLineString(segments))
            for n,line in enumerate(shapely.get_parts(shapely.simplify(lines,.00055))):
                if line.length>.0005:
                    output.record('base',str(n),list(line.coords),{'highway':highway})
    output.finish(digest)
    replace(temp,dest)
    print(pack,'overview ready',output.seq,flush=True)
