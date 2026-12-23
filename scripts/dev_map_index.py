"""Offline spatial index of licensed map features. No enterprise records in this store."""
from array import array
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import unicodedata
from uuid import uuid4
import zipfile

from shapely.geometry import shape
from shapely import contains_xy, prepare

ROOT=Path(__file__).resolve().parents[1]
SCALE=1000000
REV='geo3'
PRIORITY={'motorway':0,'trunk':1,'primary':2,'secondary':3,'tertiary':4,
          'unclassified':5,'residential':6,'living_street':6,'service':7,'road':6}
PLACES={'city':0,'town':2,'borough':3,'district':4,'suburb':5,'quarter':6,'village':7,
        'neighbourhood':8,'hamlet':9,'industrial':6,'island':6}
LOCALITY={'village','neighbourhood','hamlet','quarter','industrial'}
INDUSTRY=re.compile(r'混凝土|商砼|水泥|搅拌站|管桩|工业园|工业区|砂浆|预制|concrete|cement|precast|bê tông|xi măng|khu công nghiệp|kawasan perindustrian|industrial (park|estate)',re.I)


def normalize(s):
    s=unicodedata.normalize('NFKD',str(s or '').casefold().replace('đ','d'))
    return ' '.join(
                 re.sub(r'[^a-z0-9\u3400-\u9fff]+',' ',
                 ''.join(c for c in s if not unicodedata.combining(c))).split())


@lru_cache(maxsize=1)
def singapore():
    f=ROOT/'data/geography/5fc98424-0388-5a16-bba1-2b5dc04e5fb5_6fb7167628e77df8.json'
    if not f.is_file() or sha256(f.read_bytes()).hexdigest()!='6fb7167628e77df86aebbc75ec7f93199e85e452f35ac2f9a71d1bec7aa69be3':
        return None
    polygon=shape(json.loads(f.read_bytes()))
    prepare(polygon)
    return polygon


def market(pack,x,y):
    if pack=='guangdong':
        if 113.835<x<114.45 and 22.13<y<22.49 or 113.52<x<113.60 and 22.10<y<22.216:
            return None
        return 'CN'
    if pack=='vietnam':
        return 'VN'
    if 103.55<=x<=104.1 and 1.15<=y<=1.49:
        polygon=singapore()
        if polygon is None:return None
        if contains_xy(polygon,x,y):return 'SG'
    if 114.06<x<115.38 and 4.0<y<5.06:return None
    return 'MY'


class Index:
    def __init__(self,path):
        self.path=path
        self.db=sqlite3.connect(path)
        self.geometry=[]
        self.terms=[]
        self.seq=0
        self.db.executescript("""
          PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA cache_size=-96000;
          CREATE TABLE metadata(rev TEXT,digest TEXT);
          CREATE TABLE geometry(id INTEGER PRIMARY KEY,cc TEXT,ref TEXT,kind TEXT,priority INTEGER,label TEXT,
                                x REAL,y REAL,points BLOB,x1 REAL,x2 REAL,y1 REAL,y2 REAL);
          CREATE TABLE terms(cc TEXT,term TEXT,kind TEXT,feature INTEGER,house TEXT,postcode TEXT);
        """)

    def record(self,cc,ref,pts,tags):
        if not cc or not pts:return
        road=tags.get('highway')
        place=tags.get('place')
        label=(tags.get('name') or '')[:145]
        zh=(tags.get('name:zh-Hans') or tags.get('name:zh') or '')[:100]
        name=zh or label
        street=tags.get('addr:street','')
        house=tags.get('addr:housenumber','')
        code=tags.get('addr:postcode','').strip()
        named=bool(name and (INDUSTRY.search(name) or tags.get('landuse')=='industrial'
                         or tags.get('industrial') or tags.get('man_made')=='works'))
        points=None
        if len(pts)>1 and road in PRIORITY:
            kind='road'
            priority=PRIORITY[road]
            points=array('i',(round(n*SCALE) for pt in pts for n in pt)).tobytes()
        elif name and place in PLACES:
            kind='label'
            priority=PLACES[place]
        elif named:
            kind='poi'
            priority=9
        elif code or (street and house):
            kind='address'
            priority=12
        else:return
        xs,ys=zip(*pts)
        # An actual road vertex or point on the tagged object, never a municipal centre.
        x,y=pts[len(pts)//2]
        if len(pts)>3 and pts[0]==pts[-1] and not road:
            x,y=sum(xs[:-1])/(len(xs)-1),sum(ys[:-1])/(len(ys)-1)
        self.seq+=1
        self.geometry.append((self.seq,cc,ref,kind,priority,name,x,y,points,min(xs),max(xs),min(ys),max(ys)))
        def add(term,typ):
            value=normalize(term)
            if value:self.terms.append((cc,value,typ,self.seq,house[:30],code[:16]))
        if code and code.isdigit() and len(code) in (5,6):
            add(code,'postcode')
        if street and house:add(street,'address')
        variants={name,label,tags.get('name:en','')}-{''}
        if kind=='road':
            for v in variants:add(v,'street')
        elif named or place in LOCALITY:
            for v in variants:add(v,'poi' if named else 'locality')
        if len(self.geometry)>=6000:self.flush()

    def flush(self):
        self.db.executemany('INSERT INTO geometry VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',self.geometry)
        self.db.executemany('INSERT INTO terms VALUES(?,?,?,?,?,?)',self.terms)
        self.geometry.clear()
        self.terms.clear()

    def finish(self,digest):
        self.flush()
        self.db.executescript("""
          CREATE INDEX match_term ON terms(cc,term,kind);
          CREATE VIRTUAL TABLE bounds USING rtree(id,x1,x2,y1,y2);
          INSERT INTO bounds SELECT id,x1,x2,y1,y2 FROM geometry WHERE kind!='address';
        """)
        self.db.execute("INSERT INTO metadata VALUES(?,?)",(REV,digest))
        self.db.commit()
        self.db.close()


def build(index,pack,path):
    import osmium
    selected=osmium.filter.KeyFilter('highway','addr:housenumber','addr:postcode','place','landuse','industrial','man_made','name')
    stream=osmium.FileProcessor(path,osmium.osm.NODE|osmium.osm.WAY).with_locations('flex_mem').with_filter(selected)
    for obj in stream:
        t=obj.tags
        road=t.get('highway')
        if road:
            if not obj.is_way() or road not in PRIORITY:continue
        elif not (t.get('place') or t.get('addr:postcode') or t.get('addr:housenumber')
                  or t.get('industrial') or t.get('landuse')=='industrial' or t.get('man_made')=='works'
                  or INDUSTRY.search(t.get('name',''))):
            continue
        if obj.is_node():
            pts=[(obj.location.lon,obj.location.lat)]
        else:
            pts=[(p.lon,p.lat) for p in obj.nodes if p.location.valid()]
            if len(pts)<2:continue
        cc=market(pack,*pts[0])
        index.record(cc,obj.type_str()+str(obj.id),pts,t)
        if index.seq and index.seq%200000==0:print(pack,index.seq,flush=True)


def gazetteer(index,cc,path):
    with zipfile.ZipFile(path) as archive,archive.open(cc+'.txt') as stream:
        for raw in stream:
            r=raw.decode('utf8').rstrip('\n').split('\t')
            if len(r)<19 or r[8]!=cc or (cc=='CN' and r[10]!='30'):continue
            code=r[7]
            if r[6]!='P' or code not in ('PPLC','PPLA','PPLA2','PPLA3','PPLA4','PPLX','PPL'):continue
            xy=(float(r[5]),float(r[4]))
            zh=next((s for s in r[3].split(',') if re.fullmatch('[一-龥]{2,20}',s)),None) if cc=='CN' else None
            name=zh or r[1]
            # Gazetteer settlements are reference labels, not business coordinates.
            if code in ('PPL','PPLX'):continue
            index.record(cc,'g'+r[0],[xy],{'name':name,'place':'city' if code in ('PPLC','PPLA','PPLA2') else 'town'})


def install(assets,pack):
    path,digest=assets.verify_local(pack)
    dest=path.with_name(pack+'-'+REV+'.sqlite3')
    if dest.is_file():
        with sqlite3.connect(dest.as_uri()+'?mode=ro',uri=True) as db:
            if db.execute('SELECT * FROM metadata').fetchone()==(REV,digest):return
        raise ValueError('unexpected map revision')
    out=dest.with_name(str(uuid4())+'.building')
    idx=Index(out)
    if pack.startswith('names_'):
        gazetteer(idx,pack[6:],path)
    else:
        build(idx,pack,path)
    print(pack,'spatial index',idx.seq,flush=True)
    idx.finish(digest)
    os.replace(out,dest)
    print(pack,'ready',dest.stat().st_size,flush=True)


if __name__=='__main__':
    import sys
    from dev_map_assets import instance
    service=instance()
    for key in sys.argv[1:]:
        install(service,key)
