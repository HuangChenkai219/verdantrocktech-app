"""Reference labels across the four markets. No city centre is a route endpoint."""
from contextlib import closing
from functools import lru_cache
import os
import re
import sqlite3
from uuid import uuid4
import zipfile

import d4_workspaces as ws
from dev_map_places import file_for,VERSION
from dev_map_layers import open_geo,PACK

LEVEL={'PPLC':5,'PPLA':6,'PPLA2':8,'PPLA3':10}
NAME='reference-cities1.sqlite3'


def extract(cc,path):
    with zipfile.ZipFile(path) as z,z.open(cc+'.txt') as stream:
        for raw in stream:
            r=raw.decode('utf8').rstrip().split('\t')
            if len(r)<19 or r[8]!=cc or r[7] not in LEVEL:continue
            title=r[1]
            if cc=='CN':
                labels=[s for s in r[3].split(',') if re.fullmatch('[一-龥]{2,16}',s)]
                title=next((s for s in labels if s.endswith('市')),next(iter(labels),title))
            if not title.isprintable() or len(title)>50:continue
            yield cc,title,r[1],float(r[5]),float(r[4]),LEVEL[r[7]]


def install(assets):
    scope,_=assets.authorize()
    if not {'labels','coordinates'}<=set(scope['fields']) or 'internal_basemap' not in scope['actions']:
        raise ValueError('map permission')
    sources={cc:assets.verify_local('names_'+cc) for cc in PACK if cc in scope['countries']}
    root=next(iter(sources.values()))[0].parent
    target=ws.safe_path(root/NAME)
    with ws.file_lock(root/'cities.lock'):
        if target.exists():return
        tmp=ws.safe_path(root/(str(uuid4())+'.building'))
        with closing(sqlite3.connect(tmp)) as db:
            db.executescript('CREATE TABLE metadata(cc PRIMARY KEY,digest);CREATE TABLE cities(cc,title,alias,x,y,z);')
            for cc,(path,digest) in sources.items():
                db.execute('INSERT INTO metadata VALUES(?,?)',(cc,digest))
                db.executemany('INSERT INTO cities VALUES(?,?,?,?,?,?)',extract(cc,path))
                print('verified city references',cc,db.execute('SELECT count(*) FROM cities WHERE cc=?',(cc,)).fetchone()[0],flush=True)
            db.commit()
        if assets.authorize()[0]!=scope or any(assets.verify_local('names_'+cc)!=item for cc,item in sources.items()):
            raise ValueError('city source changed')
        os.replace(tmp,target)


@lru_cache(maxsize=4)
def _labels(path,stamp,checks):
    with closing(open_geo(path)) as db:
        metadata=dict(db.execute('SELECT * FROM metadata'))
        return [list(row) for row in db.execute('SELECT cc,title,alias,x,y,z FROM cities ORDER BY z,title')
                if metadata.get(row[0]) and metadata.get(row[0])==dict(checks).get(row[0])]


def cities(root,scope):
    path=root/NAME
    if not path.is_file() or path.is_symlink():return []
    try:
        checks=[]
        for cc in scope['countries']:
            if cc not in PACK:continue
            labels=file_for(root,cc)
            if not labels.is_file() or labels.is_symlink():continue
            with closing(open_geo(labels)) as db:
                row=db.execute('SELECT names FROM metadata WHERE version=? AND market=?',(VERSION,cc)).fetchone()
                if row:checks.append((cc,row[0]))
        stat=path.stat()
        return _labels(path,(stat.st_size,stat.st_ino,stat.st_mtime_ns),tuple(checks))
    except (OSError,sqlite3.Error):return []
