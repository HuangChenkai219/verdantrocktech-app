"""Offline auxiliary place-name and administrative boundary index. No lead inputs."""
import os
import re
import sqlite3
from contextlib import closing
from uuid import uuid4
import zipfile

import shapely
from dev_map_index import market, normalize
from dev_map_layers import open_geo, PACK

VERSION='places1'
COUNTRIES=('CN','MY','VN','SG')
CITY_CODES={'PPLC','PPLA','PPLA2','PPLA3','PPLA4'}
INDUSTRIAL=re.compile(r'混凝土|水泥|制品|工厂|搅拌|管桩|砂浆|工业|科技园|产业园|有限公司|厂区|'
                      r'\b(?:works|cement|concrete|precast|pile|piles|industrial|perindustrian|perusahaan|kilang|bhd)\b',re.I)
BUILDING=re.compile(r'大厦|商业中心|商务中心|写字楼|广场|办公楼|\b(?:menara|wisma|mall|plaza|tower|centre|complex|building|square)\b',re.I)


def file_for(root,cc):
    if cc not in COUNTRIES:
        raise ValueError('unsupported market')
    return root / (cc+'-'+VERSION+'.sqlite3')


def schema(db):
    db.executescript("""
    CREATE TABLE metadata(version TEXT,market TEXT,roads TEXT,names TEXT);
    CREATE TABLE places(name TEXT,kind TEXT,ref TEXT,x REAL,y REAL,road TEXT,number TEXT,postcode TEXT);
    CREATE TABLE boundary(ref TEXT PRIMARY KEY,level INTEGER,wkb BLOB);
    CREATE TABLE aliases(name TEXT,ref TEXT);
    """)


def names(db,cc,path):
    with zipfile.ZipFile(path) as archive,archive.open(cc+'.txt') as stream:
        for line in stream:
            r=line.decode('utf8').split('\t')
            if len(r)<19 or r[8]!=cc or (cc=='CN' and r[10]!='30'):continue
            if r[7] in CITY_CODES or r[7]=='ADM4':
                kind='anchor'
            elif r[7] in ('PPL','PPLF','PPLX') and int(r[14] or 0)<10000:
                kind='settlement'
            else:continue
            labels=[r[1],r[2],*r[3].split(',')]
            if cc=='CN':
                labels=[v for v in labels if re.fullmatch(r'[一-龥]{2,18}',v)]
            elif cc=='VN':
                labels=[v for v in labels if re.match(r'^(thon|ap|ban|xom|khu pho) ',normalize(v))]
            else:
                labels=[v for v in labels if re.match(r'^(?:Kampung|Taman|Kawasan|Perindustrian|Bandar) ',v,re.I)]
            for value in set(map(normalize,labels)):
                if value:
                    db.execute("INSERT INTO places VALUES (?,?,?,?,?,'','','')",
                               (value,kind,'g'+r[0],float(r[5]),float(r[4])))


def kind_of(t,label):
    place=t.get('place')
    if place in ('city','town','borough','district','municipality','county','state'):
        return 'anchor'
    if place in ('village','suburb','neighbourhood','hamlet','quarter'):
        return 'settlement'
    if (t.get('landuse')=='industrial' or t.get('industrial') or t.get('man_made')=='works'
            or place=='industrial' or INDUSTRIAL.search(label)):
        return 'industry'
    if (t.get('office') or t.get('building') in ('commercial','office','industrial','retail')
            or BUILDING.search(label)):
        return 'building'
    # Only named sites, never ordinary transport stops or personal addresses.
    return None


def features(db,cc,path):
    import osmium
    factory=osmium.geom.WKBFactory()
    stream=(osmium.FileProcessor(path).with_locations('flex_mem')
            .with_areas(osmium.filter.TagFilter(('boundary','administrative')))
            .with_filter(osmium.filter.KeyFilter('name','name:zh','name:en','name:zh-Hans')))
    pack=PACK[cc]
    for obj in stream:
        tags=obj.tags
        if obj.is_relation() or tags.get('highway') or tags.get('public_transport'):continue
        if obj.is_area():
            if tags.get('boundary')!='administrative' or obj.from_way():continue
            level=tags.get('admin_level','')
            if not level.isdigit() or not 4<=int(level)<=11:continue
            aliases={normalize(tags.get(k)) for k in ('name','name:zh','name:zh-Hans','name:en','name:ms')}-{''}
            if not aliases:continue
            try:
                area=shapely.from_wkb(factory.create_multipolygon(obj))
                if not area.is_valid:area=shapely.make_valid(area)
                if area.is_empty or area.area<=0:continue
            except (RuntimeError,shapely.errors.GEOSException):
                continue
            ref='r'+str(obj.orig_id())
            db.execute('INSERT INTO boundary VALUES(?,?,?)',(ref,int(level),shapely.to_wkb(area)))
            db.executemany('INSERT INTO aliases VALUES(?,?)',[(n,ref) for n in aliases])
            continue
        label=tags.get('name') or tags.get('name:zh') or tags.get('name:en') or ''
        kind=kind_of(tags,label)
        if cc=='VN' and not kind:
            name=normalize(label)
            if re.search(r'\b(?:khu cong nghiep|cum cong nghiep|kcn|xi mang|be tong)\b',name):
                kind='industry'
            elif re.match(r'(?:toa nha|cao oc) ',name):
                kind='building'
        if not kind:continue
        if obj.is_node():
            if not obj.location.valid():continue
            x,y=obj.location.lon,obj.location.lat
        else:
            if not obj.is_way() or len(obj.nodes)<4 or not obj.is_closed():continue
            pts=[(p.lon,p.lat) for p in obj.nodes if p.location.valid()]
            if len(pts)!=len(obj.nodes):continue
            try:
                geom=shapely.Polygon(pts)
                if geom.is_empty or not geom.is_valid:continue
                pt=geom.representative_point()
                x,y=pt.x,pt.y
            except shapely.errors.GEOSException:continue
        if market(pack,x,y)!=cc:continue
        ref=obj.type_str()+str(obj.id)
        aliases={normalize(tags.get(k)) for k in ('name','name:zh','name:zh-Hans','name:en','name:ms','name:vi')}-{''}
        values=(kind,ref,x,y,normalize(tags.get('addr:street')),normalize(tags.get('addr:housenumber')),
                tags.get('addr:postcode','')[:10])
        db.executemany('INSERT INTO places VALUES(?,?,?,?,?,?,?,?)',
                       [(n,*values) for n in aliases if 2<=len(n)<=155])


def install(assets,cc):
    if cc not in COUNTRIES:raise ValueError('market')
    path,roads=assets.verify_local(PACK[cc])
    gazetteer,digest=assets.verify_local('names_'+cc)
    dest=file_for(path.parent,cc)
    meta=(VERSION,cc,roads,digest)
    if dest.is_file():
        with closing(open_geo(dest)) as db:
            if db.execute('SELECT * FROM metadata').fetchone()==meta:return
        raise ValueError('changed geography')
    staging=dest.with_name(str(uuid4())+'.building')
    with closing(sqlite3.connect(staging)) as db:
        db.executescript('PRAGMA journal_mode=OFF; PRAGMA temp_store=MEMORY;')
        schema(db)
        features(db,cc,path)
        names(db,cc,gazetteer)
        db.executescript("""
        CREATE INDEX by_name ON places(name,kind);
        CREATE INDEX by_area ON aliases(name);
        """)
        db.execute('INSERT INTO metadata VALUES(?,?,?,?)',meta)
        db.commit()
        print(cc,'features',db.execute('select kind,count(*) from places group by kind').fetchall(),
              'boundaries',db.execute('select level,count(*) from boundary group by level').fetchall(),flush=True)
    if assets.verify_local('names_'+cc)[1]!=digest:raise ValueError('changed labels')
    os.replace(staging,dest)


if __name__=='__main__':
    from dev_map_assets import instance
    source=instance()
    for code in COUNTRIES:
        install(source,code)
