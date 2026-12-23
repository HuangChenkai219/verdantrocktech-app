"""A local side index for multilingual road keys and the ramps omitted by geo3.

The geometry for ordinary streets stays in the original spatial store. Its
row IDs are used only with the same source digest and revision.
"""
from array import array
from contextlib import closing
import os
import re
import sqlite3
import time
from uuid import uuid4

from dev_map_index import REV, SCALE, normalize, market
from dev_map_layers import open_geo, AREAS

VERSION='road1'
LINKS={'motorway_link':0,'trunk_link':1,'primary_link':2,'secondary_link':3,'tertiary_link':4}
NAMES=('name','name:zh-Hans','name:zh','name:ms','name:vi','name:en','official_name',
       'loc_name','alt_name','short_name','old_name','name:zh_pinyin','ref')
MY_PREFIX={'jln':'jalan','lrg':'lorong','lbh':'lebuh','lbr':'lebuhraya','j':'jalan',
           'pers':'persiaran','psrn':'persiaran','lrgm':'lorong'}
SG_TYPES={'ave':'avenue','rd':'road','st':'street','dr':'drive','cres':'crescent',
          'blvd':'boulevard','ter':'terrace','ln':'lane','pl':'place','ctrl':'central',
          'ind':'industrial','bt':'bukit','jln':'jalan','upp':'upper'}


def road_key(cc,text):
    name=normalize(text)
    if not name:return ''
    if cc=='MY':
        words=name.split()
        words[0]=MY_PREFIX.get(words[0],words[0])
        words=[{'sg':'sungai','kg':'kampung','tmn':'taman','bdr':'bandar'}.get(w,w) for w in words]
        return ' '.join(words)
    if cc=='SG':
        return ' '.join(SG_TYPES.get(w,w) for w in name.split())
    if cc=='VN':
        return re.sub(r'^d ','duong ',re.sub(r'^ql ?(?=\d)','quoc lo ',name))
    if cc=='CN':
        return re.sub(r'^([gs])\s+(\d)',r'\1\2',name)
    return name


def road_names(cc,tags):
    names={}
    for tag in NAMES:
        raw=tags.get(tag)
        if not raw:continue
        for part in re.split('[;；]',raw):
            key=road_key(cc,part)
            if not key or len(key)>90 or key.isdecimal():continue
            if cc=='CN':
                if tag=='ref':
                    m=re.fullmatch(r'([gsx])(\d{2,4})',key)
                    if m:
                        suffix={'g':'国道','s':'省道','x':'县道'}[m[1]]
                        names[m[2]+suffix]='ref'
                        names[suffix+m[2]]='ref'
                    else:continue
                if len(key)<2:continue
            elif len(key)<4 or key in {'jalan','lorong','duong','highway','road','street','route','lane'}:continue
            names.setdefault(key,tag)
    return names


def index_path(root,pack):
    if pack not in AREAS:raise ValueError('market')
    return root/f'{pack}-{VERSION}.sqlite3'


def build(assets,pack):
    import osmium
    source,digest=assets.verify_local(pack)
    root=source.parent
    path=index_path(root,pack)
    meta=(VERSION,REV,digest)
    if path.exists():
        with closing(open_geo(path)) as db:
            if db.execute('SELECT * FROM metadata').fetchone()==meta:return
        raise ValueError('road index version mismatch')
    started=time.monotonic()
    with closing(open_geo(root/f'{pack}-{REV}.sqlite3')) as original:
        if original.execute('SELECT rev,digest FROM metadata').fetchone()!=(REV,digest):
            raise ValueError('incompatible map')
        keys={int(ref[1:]):(i,cc) for i,ref,cc in original.execute(
              "SELECT id,ref,cc FROM geometry WHERE kind='road'")}
    stage=path.with_name(str(uuid4())+'.building')
    with closing(sqlite3.connect(stage)) as db:
        db.executescript("""
        PRAGMA journal_mode=OFF; PRAGMA temp_store=MEMORY; PRAGMA cache_size=-48000;
        CREATE TABLE metadata(version TEXT,base TEXT,digest TEXT);
        CREATE TABLE names(cc TEXT,term TEXT,gid INTEGER,attribute TEXT);
        CREATE TABLE connections(id INTEGER PRIMARY KEY, rank INTEGER, name TEXT, points BLOB);
        CREATE VIRTUAL TABLE extents USING rtree(id,left,right,bottom,top);
        """)
        batch=[];links=0;total=0
        stream=osmium.FileProcessor(source,osmium.osm.NODE|osmium.osm.WAY).with_locations('flex_mem')
        for way in stream.with_filter(osmium.filter.KeyFilter('highway')):
            if not way.is_way():continue
            tags=way.tags;kind=tags.get('highway')
            if kind in LINKS:
                pts=[(n.lon,n.lat) for n in way.nodes if n.location.valid()]
                if len(pts)<2 or len(pts)!=len(way.nodes) or not market(pack,*pts[0]):continue
                xs,ys=zip(*pts)
                blob=array('i',(round(v*SCALE) for xy in pts for v in xy)).tobytes()
                name=(tags.get('name:zh-Hans') or tags.get('name:zh') or tags.get('name') or '')[:120]
                db.execute('INSERT INTO connections VALUES(?,?,?,?)',(way.id,LINKS[kind],name,blob))
                db.execute('INSERT INTO extents VALUES(?,?,?,?,?)',(way.id,min(xs),max(xs),min(ys),max(ys)))
                links+=1
            value=keys.get(way.id)
            if value is None or tags.get('access') in ('private','no') or tags.get('motor_vehicle') in ('no','private'):continue
            gid,cc=value
            for term,attribute in road_names(cc,tags).items():
                batch.append((cc,term,gid,attribute))
            if len(batch)>6000:
                db.executemany('INSERT INTO names VALUES(?,?,?,?)',batch)
                total+=len(batch);batch.clear()
        db.executemany('INSERT INTO names VALUES(?,?,?,?)',batch)
        db.execute('CREATE INDEX lookup ON names(cc,term)')
        db.execute('INSERT INTO metadata VALUES(?,?,?)',meta)
        db.commit()
    os.replace(stage,path)
    print(pack,'keys',total+len(batch),'links',links,'seconds',round(time.monotonic()-started,1),flush=True)


if __name__=='__main__':
    from dev_map_assets import instance
    assets=instance()
    for name in AREAS:build(assets,name)
