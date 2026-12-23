"""Local visitor search. Only map features are searched, never recent device fixes."""
from contextlib import closing
from functools import lru_cache
import re

import shapely
from dev_map_index import REV, normalize
from dev_map_landmarks import open_bound
from dev_map_layers import PACK, open_geo
from dev_map_match import EXTENTS, inside, km
from dev_map_places import VERSION, file_for
from verdantrock_leads.api.auth import ApiError

MARKETS={'CN':'广东省','SG':'新加坡','MY':'马来西亚','VN':'越南'}
NEEDED={'roads','regions','public_place','address','coordinates'}


def display(value):
    return value.title() if value.isascii() else value


class Areas:
    """Cache only release-bound public boundaries. Never cache searches, candidates or routes."""
    def __init__(self,db,cc):
        self.cc=cc
        self.names=[]
        self.prefixes={}
        polygons=[]
        if cc!='SG':
            aliases={}
            for ref,name in db.execute('SELECT ref,name FROM aliases'):
                aliases.setdefault(ref,[]).append(name)
            for ref,level,wkb in db.execute('SELECT ref,level,wkb FROM boundary WHERE level<=6 ORDER BY level'):
                values=aliases.get(ref,[])
                if not values:continue
                name=max(values,key=lambda x:(bool(re.search('[一-龥]',x))==(cc=='CN'),len(x)))
                geom=shapely.from_wkb(wkb)
                if geom.is_empty:continue
                if cc=='CN':
                    if level==4:continue
                    if name.endswith(('市','区','县')):self.prefixes[name]=geom
                    if level==5 and name.endswith('市'):self.prefixes[name[:-1]]=geom
                polygons.append(geom)
                self.names.append(display(name))
        self.tree=shapely.STRtree(polygons)

    def address(self,x,y):
        indices=self.tree.query(shapely.Point(x,y),predicate='intersects')
        return ' · '.join(dict.fromkeys([MARKETS[self.cc],*(self.names[i] for i in sorted(indices))]))

    def split(self,text):
        if self.cc!='CN':return text,None
        text=re.sub('^广东省? *','',text)
        boundary=None
        for _ in range(2):
            part=next((s for s in sorted(self.prefixes,key=len,reverse=True) if text.startswith(s)
                       and len(text[len(s):].strip())>=2),None)
            if not part:break
            text=text[len(part):].strip()
            poly=self.prefixes[part]
            boundary=poly if boundary is None else boundary.intersection(poly)
        return text,boundary


@lru_cache(maxsize=4)
def areas(path,stamp,cc,digest):
    with closing(open_geo(path)) as db:
        db.execute('PRAGMA temp_store=MEMORY')
        if db.execute('SELECT version,market,roads FROM metadata').fetchone()!=(VERSION,cc,digest):
            raise ValueError('unbound geography')
        return Areas(db,cc)


def nearby_road(base,cc,x,y,exclude=''):
    best=None
    for name,a,b in base.execute("""SELECT g.label,g.x,g.y FROM bounds b JOIN geometry g ON g.id=b.id
        WHERE b.x1<? AND b.x2>? AND b.y1<? AND b.y2>? AND g.kind='road' AND g.cc=? AND g.label!='' LIMIT 80""",
        (x+.004,x-.004,y+.004,y-.004,cc)):
        if normalize(name)==exclude:continue
        distance=km((a,b),(x,y))
        if distance<.4 and (best is None or distance<best[0]):best=distance,name
    return best[1]+'附近' if best else ''


def lookup(base,aux,admin,text):
    cc=admin.cc
    needle,boundary=admin.split(text)
    if len(needle)<2 or boundary is not None and boundary.is_empty:return []
    west,south,east,north=boundary.bounds if boundary is not None else EXTENTS[cc]
    # Match a specific door number as such. A street alone is never that house.
    street=house=''
    if cc=='CN':
        number=re.fullmatch(r'(.+?(?:路|道|街|巷|弄|里|区|园)) *(\d+[a-z]?)号?',needle)
        if number:street,house=number.groups()
    else:
        number=re.fullmatch(r'(\d+[a-z]?) (.{2,})',needle)
        if number:house,street=number.groups()
    window=(cc,west,east,south,north)
    ranked=[]
    seen=set()

    def add(ref,name,kind,x,y,road='',number='',postcode=''):
        if not name or ref in seen or not inside(EXTENTS[cc],x,y):return
        if boundary is not None and not shapely.intersects_xy(boundary,x,y):return
        if cc=='CN' and number.isdecimal():number+='号'
        addr=(road+number if cc=='CN' else ' '.join(filter(None,[number,road,postcode])))
        score=(kind=='stop',name!=text,name!=needle,not addr,not name.startswith(needle),len(name))
        ranked.append((score,ref,name,kind,x,y,addr))
        seen.add(ref)

    # Try indexed prefixes first, then bounded substring matches for incomplete names.
    terms=list(dict.fromkeys((text,needle)))
    if cc=='CN' and '科技工业园' in needle:terms.append(needle.replace('科技工业园','科技园'))
    for term in terms:
        for match,params in [('term>=? AND term<?',(term,term+chr(0x10ffff))),
                             ('instr(term,?)>0',(term,))]:
            if match.startswith('instr') and (len(ranked)>=16 or house):continue
            for name,kind,ref,x,y,road,num,postal in aux.execute("""SELECT term,kind,ref,x,y,street,house,postcode
                    FROM anchors WHERE cc=? AND x BETWEEN ? AND ? AND y BETWEEN ? AND ?
                    AND kind!='place' AND """+match+" LIMIT 180",(*window,*params)):
                add(ref,name,kind,x,y,road,num,postal)
    if house:
        for name,kind,ref,x,y,road,num,postal in aux.execute("""SELECT term,kind,ref,x,y,street,house,postcode
                FROM anchors WHERE cc=? AND street!='' AND street IN (?,?,?) AND x BETWEEN ? AND ?
                AND y BETWEEN ? AND ? LIMIT 1500""",(cc,street,street+house,street+house+'号',*window[1:])):
            if road==street and num.removesuffix('号')!=house:continue
            add(ref,name or needle,'address',x,y,road,num,postal)
        for name,ref,x,y,num,postal in base.execute("""SELECT label,ref,x,y,house,postcode FROM terms t
                JOIN geometry g ON t.feature=g.id WHERE t.cc=? AND t.term=? AND t.kind='address'
                AND t.house IN (?,?) LIMIT 180""",(cc,street,house,house+'号')):
            add(ref,name or needle,'address',x,y,street,num,postal)
    else:
        for term in dict.fromkeys((text,needle)):
            for name,gid,x,y in aux.execute("""SELECT term,gid,x,y FROM roads WHERE cc=? AND x BETWEEN ? AND ?
                    AND y BETWEEN ? AND ? AND term>=? AND term<? LIMIT 240""",(*window,term,term+chr(0x10ffff))):
                add('road'+str(gid),name,'road',x,y)
    result=[]
    for _,ref,name,kind,x,y,addr in sorted(ranked):
        xy=[x,y]
        if any(normalize(i['name'])==name and km(i['point'],xy)<(1.4 if kind=='road' else .12) for i in result):continue
        region=admin.address(x,y)
        if not addr:
            near=nearby_road(base,cc,x,y,name if kind=='road' else '')
            addr=('路段 · '+(near or '选中后在地图核对')) if kind=='road' else near or '未标明街道，选中后在地图核对'
        if kind=='stop':addr='交通站点 · '+addr
        result.append(dict(name=display(name),kind=kind,region=region,address=display(addr),point=xy))
        if len(result)>=16:break
    return result


def search(service,country,query):
    scope,_=service.authorize()
    cc=country.upper()
    text=normalize(query)
    if cc not in PACK or not 2<=len(text)<=140:raise ValueError('invalid search')
    if cc not in scope['countries'] or not NEEDED<=set(scope['fields']) or 'local_match' not in scope['actions']:
        raise ApiError('scope_forbidden',403)
    root=service.root(scope)
    pack=PACK[cc]
    feature=root/(pack+'-'+REV+'.sqlite3')
    boundary=file_for(root,cc)
    if any(not p.is_file() or p.is_symlink() for p in (feature,boundary)):
        raise ApiError('map_search_unavailable',503)
    with closing(open_geo(feature)) as base:
        base.execute('PRAGMA temp_store=MEMORY')
        rev,digest=base.execute('SELECT rev,digest FROM metadata').fetchone()
        aux=open_bound(root,pack,digest) if rev==REV else None
        if aux is None:raise ApiError('map_search_unavailable',503)
        with closing(aux):
            aux.execute('PRAGMA temp_store=MEMORY')
            admin=areas(boundary,boundary.stat().st_mtime_ns,cc,digest)
            items=lookup(base,aux,admin,text)
    if service.authorize()[0]!=scope:raise ApiError('scope_forbidden',403)
    return dict(items=items,crs='WGS84',country=country)
