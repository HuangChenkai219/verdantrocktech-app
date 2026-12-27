"""Global city-name lookup. No online geocoding or inference of visit coordinates."""
from contextlib import closing
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile
import os
import re
import sqlite3

import d4_workspaces as ws
from dev_map_index import normalize
from dev_map_layers import open_geo
from dev_map_online_review import CITIES
from verdantrock_leads.worker.contracts import WorkerError

FILE='city-reference-2026-v1.sqlite3'
SOURCE='geonames_cities'


def build(db,raw):
    db.executescript('''CREATE TABLE cities(id INTEGER PRIMARY KEY,cc,title,local,x REAL,y REAL,population INTEGER);
        CREATE TABLE aliases(term TEXT,id INTEGER,PRIMARY KEY(term,id)) WITHOUT ROWID;''')
    used=0
    with ZipFile(BytesIO(raw)) as archive:
        member=archive.getinfo('cities500.txt')
        if member.file_size>160_000_000:raise ValueError('city file')
        with archive.open(member) as stream:
            for line in stream:
                r=line.decode('utf8').rstrip().split('\t')
                if len(r)!=19 or r[6]!='P' or not re.fullmatch('[A-Z]{2}',r[8]):continue
                x,y=float(r[5]),float(r[4])
                if not -180<=x<=180 or not -85<=y<=85:continue
                aliases={normalize(r[1]),normalize(r[2])}
                chinese=[]
                for word in r[3].split(','):
                    if re.fullmatch('[一-龥]{2,24}',word):
                        chinese.append(word)
                        aliases.add(word)
                        if word.endswith('市'):aliases.add(word[:-1])
                for word in (r[1],r[2],*chinese[:2]):
                    if word:aliases.add(word.strip().casefold())
                key=int(r[0])
                db.execute('INSERT INTO cities VALUES(?,?,?,?,?,?,?)',
                    (key,r[8],chinese[0] if chinese else r[1],r[1],x,y,int(r[14] or 0)))
                db.executemany('INSERT OR IGNORE INTO aliases VALUES(?,?)',
                    [(name,key) for name in aliases if 2<=len(name)<=120])
                used+=1
    return used


def install(online):
    scope,_=online.directory.authorize()
    root=ws.safe_path(online.directory.owner.directory/'geography'/scope['parent'])
    path=ws.safe_path(root/FILE)
    with ws.file_lock(root/'cities-world.lock'):
        with online.directory.worker.store.connect() as db:
            if db.execute("SELECT 1 FROM provider_usage WHERE provider=?",(SOURCE,)).fetchone():
                raise WorkerError('unsafe_resume')
        if path.exists():raise WorkerError('unsafe_resume')
        key=str(uuid4())
        tmp=ws.safe_path(root/(key+'.building'))
        def parse(raw):
            with closing(sqlite3.connect(tmp)) as db:
                db.executescript('PRAGMA temp_store=MEMORY; PRAGMA journal_mode=OFF; PRAGMA cache_size=-96000;')
                count=build(db,raw)
                if count<100000:raise ValueError('incomplete')
                db.execute('CREATE TABLE metadata(version,source,revision,operation)')
                db.execute('INSERT INTO metadata VALUES(1,?,?,?)',(SOURCE,scope['parent'],key))
                db.commit()
                if db.execute('PRAGMA quick_check').fetchone()!=('ok',):raise ValueError('integrity')
                return count
        count=online.transport.fetch(scope,key,SOURCE,'download',CITIES,parse)
        if online.directory.authorize()[0]!=scope:raise WorkerError('authorization_scope')
        os.replace(tmp,path)
        return count


def chinese_form(text,*,traditional=False):
    """Match both Chinese scripts in the offline gazetteer without sending text."""
    if os.name!='nt' or not re.search('[一-龥]',text):return text
    import ctypes
    # LCMapStringEx, LCMAP_TRADITIONAL_CHINESE / LCMAP_SIMPLIFIED_CHINESE.
    flags=0x04000000 if traditional else 0x02000000
    target=ctypes.create_unicode_buffer(len(text)*3+3)
    size=ctypes.windll.kernel32.LCMapStringEx('zh-CN',flags,text,-1,target,len(target),None,None,0)
    return target.value if size else text


def search(service,query):
    scope,_=service.authorize()
    path=service.root(scope)/FILE
    if not path.is_file() or path.is_symlink():return dict(items=[])
    with closing(open_geo(path)) as db:
        db.execute('PRAGMA temp_store=MEMORY')
        if db.execute('SELECT version,source,revision FROM metadata').fetchone()!=(1,SOURCE,scope['revision']):
            return dict(items=[])
        basic=query.strip().casefold()
        matches={}
        for term in dict.fromkeys((normalize(query),basic,chinese_form(basic),chinese_form(basic,traditional=True))):
            if not 2<=len(term)<=120:continue
            for i,cc,title,alias,x,y,population,match in db.execute("""SELECT c.id,c.cc,c.title,c.local,c.x,c.y,c.population,a.term
                    FROM aliases a JOIN cities c ON c.id=a.id WHERE a.term>=? AND a.term<?
                    ORDER BY a.term!=?,c.population DESC,c.id LIMIT 12""",(term,term+chr(0x10ffff),term)):
                score=(match!=term,-population,i)
                if i not in matches or score<matches[i][0]:
                    matches[i]=(score,[cc,chinese_form(title),alias,x,y,10])
        return dict(items=[value for _,value in sorted(matches.values())[:8]])
