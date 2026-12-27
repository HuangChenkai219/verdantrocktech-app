"""Locally installed reference boundaries. Never an enterprise or geocoding input."""
from contextlib import closing
from datetime import datetime
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from struct import unpack_from,error as StructError
from types import SimpleNamespace
from zipfile import ZipFile,BadZipFile
import sqlite3
import unicodedata

import shapely
from dev_map_regions import file_for,open_geo,VERSION,outline
from dev_map_admin import KEY,rules,review
from verdantrock_leads.worker.contracts import WorkerError


@lru_cache(maxsize=1)
def guangdong(path,stamp):
    with closing(open_geo(path)) as db:
        if db.execute('SELECT version,market FROM metadata').fetchone()!=(VERSION,'CN'):return []
        rows=db.execute("""SELECT wkb FROM boundary b WHERE level=4
            AND EXISTS(SELECT 1 FROM aliases a WHERE a.ref=b.ref AND a.name='广东省')""").fetchall()
        if len(rows)!=1:return []
        area=outline('CN','广东省',shapely.from_wkb(rows[0][0]).simplify(.008))
        return [area] if area else []


def records(dbf,shp):
    """Read only polygon records and three public fields of the fixed NE product."""
    count,header,width=unpack_from('<IHH',dbf,4)
    if count>12000 or header+width*count>len(dbf) or unpack_from('<I',shp,32)[0]!=5:
        raise ValueError('invalid_admin1')
    columns={}
    start=1
    for at in range(32,header-1,32):
        key=dbf[at:at+11].split(b'\0')[0].decode('ascii').lower()
        length=dbf[at+16]
        columns[key]=slice(start,start+length)
        start+=length
    if start!=width or not {'adm0_a3','name','name_zh'}<=set(columns):raise ValueError('admin_fields')
    pos=100
    for i in range(count):
        number,words=unpack_from('>II',shp,pos)
        pos+=8
        end=pos+2*words
        if number!=i+1 or end>len(shp):raise ValueError('admin_index')
        row=dbf[header+i*width:header+(i+1)*width]
        cc=row[columns['adm0_a3']].strip(b' \0')
        if row[:1]==b' ' and cc in (b'CHN',b'VNM'):
            name=row[columns['name']].strip(b' \0').decode()
            zh=row[columns['name_zh']].strip(b' \0').decode()
            yield cc,name,zh,memoryview(shp)[pos:end]
        pos=end


def geometry(record):
    if unpack_from('<I',record)[0]!=5:raise ValueError('admin_type')
    parts,n=unpack_from('<II',record,36)
    base=44+4*parts
    if not 0<parts<=n or base+n*16>len(record):raise ValueError('admin_shape')
    indices=(*unpack_from('<%dI'%parts,record,44),n)
    polygons=[]
    for first,last in zip(indices,indices[1:]):
        if last<=first+3 or last>n:raise ValueError('admin_ring')
        ring=shapely.LinearRing([unpack_from('<dd',record,base+16*j) for j in range(first,last)])
        if ring.is_ccw and polygons:polygons[-1][1].append(ring)
        else:polygons.append((ring,[]))
    return shapely.MultiPolygon([shapely.Polygon(*p) for p in polygons]).simplify(.008)


def decode(blob):
    stem='ne_10m_admin_1_states_provinces'
    with ZipFile(BytesIO(blob)) as z:
        def get(ext):
            member=z.getinfo(stem+ext)
            if member.file_size>105_000_000:raise ValueError('admin_size')
            return z.read(member)
        dbf,shp=get('.dbf'),get('.shp')
    result=[]
    khanh={}
    for cc,name,zh,record in records(dbf,shp):
        key=unicodedata.normalize('NFKD',name).encode('ascii','ignore').decode().lower()
        if cc==b'CHN':
            # The source contains island groups as well as first-level units.
            # Keep the base geography, but do not count an island group as a province.
            if not zh.endswith(('省','市','自治区')):continue
            label=zh
            item=outline('CN',label,geometry(record))
            if item:result.append(item)
        elif key in ('khanh hoa','ninh thuan'):
            khanh[key]=geometry(record)
    # Current VN shapes are preferred. Never paint the superseded 63-division map.
    if len(khanh)==2:
        area=outline('VN','庆和省',shapely.union_all([shapely.make_valid(p) for p in khanh.values()]))
        if area:result.append(area)
    if len({r['label'] for r in result if r['country']=='cn'})!=31:raise ValueError('admin_incomplete')
    return result


@lru_cache(maxsize=1)
def checked(path,stamp,digest):
    blob=path.read_bytes()
    if len(blob)>25_000_000 or sha256(blob).hexdigest()!=digest:raise ValueError('admin_digest')
    return decode(blob)


def installed(service,scope,path):
    # Recheck the signed one-time download against this map and its receipt.
    # Only the public local reference layer uses the existing offline policy.
    policy=rules(scope)
    with service.management.connect() as db:
        value,actor=review._latest(db,SimpleNamespace(management=service.management),policy.KIND,policy.ACTION)
        if not value or actor!=scope['binding']['owner']:return []
        issued=datetime.fromisoformat(value['issued_at'])
        if issued>service.worker.clock() or value!=policy.policy(scope['binding'],value['revision'],issued):return []
        receipts=db.execute("""SELECT json_extract(value,'$.body_sha256') FROM objects
             WHERE kind=? AND owner=? AND json_extract(value,'$.grant')=?
             AND json_extract(value,'$.channel')=? AND json_extract(value,'$.http_status')=200
             AND json_extract(value,'$.body_state')='complete'""",
             (service.source+'_receive',actor,value['revision'],KEY)).fetchall()
    if len(receipts)!=1:return []
    st=path.stat()
    if st.st_size>25_000_000:return []
    return checked(path,(st.st_ino,st.st_size,st.st_mtime_ns),receipts[0][0])


def provinces(service,scope,regions):
    root=service.root(scope)
    path=root/(KEY+'.zip')
    if path.is_file() and not path.is_symlink():
        try:
            known={(r['country'],r['label']) for r in regions}
            if items:=installed(service,scope,path):
                return [r for r in items if (r['country'],r['label']) not in known]
        except (ValueError,KeyError,BadZipFile,StructError,sqlite3.Error,OSError,WorkerError,shapely.errors.GEOSException):
            pass
    path=file_for(root,'CN')
    if path.is_file() and not path.is_symlink():
        try:return guangdong(path,path.stat().st_mtime_ns)
        except (OSError,sqlite3.Error,shapely.errors.GEOSException):pass
    return []
