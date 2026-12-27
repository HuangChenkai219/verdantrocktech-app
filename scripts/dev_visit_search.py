"""Local visitor search. Only map features are searched, never recent device fixes."""
from contextlib import closing
from functools import lru_cache
import sqlite3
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
        self.districts={}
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
                    if level==6 and len(name)>=3 and name.endswith(('区','县','市')):
                        self.districts.setdefault(name[:-1],[]).append(geom)
                elif cc in ('MY','VN'):
                    for v in values:
                        short=re.sub(r'^(?:thanh pho |tinh |daerah |negeri )| (?:city|province|district)$','',v)
                        for label in {v,short}:
                            if len(label)>=3:
                                hits=self.districts.setdefault(label,[])
                                if not hits or hits[-1] is not geom:hits.append(geom)
                polygons.append(geom)
                self.names.append(display(name))
        self.tree=shapely.STRtree(polygons)

    def address(self,x,y):
        indices=self.tree.query(shapely.Point(x,y),predicate='intersects')
        return ' · '.join(dict.fromkeys([MARKETS[self.cc],*(self.names[i] for i in sorted(indices))]))

    def split(self,text):
        if self.cc=='SG':
            return re.sub(r'^(?:singapore|新加坡) +| +(?:singapore|新加坡)$','',text),None
        if self.cc in ('MY','VN'):
            for label in sorted(self.districts,key=len,reverse=True):
                if not (text.startswith(label+' ') or text.endswith(' '+label)):continue
                polygons=self.districts[label]
                if len(polygons)!=1:continue
                rest=text[len(label)+1:] if text.startswith(label+' ') else text[:-len(label)-1]
                if len(rest)>=2:return rest,polygons[0]
            return text,None
        if self.cc!='CN':return text,None
        text=re.sub('^广东省? *','',text)
        boundary=None
        for _ in range(2):
            # A short district name is useful only under a matching city.
            choices=self.prefixes.copy()
            if boundary is not None:
                for short,polys in self.districts.items():
                    if not text.startswith(short):continue
                    hits=[p for p in polys if boundary.intersects(p) and boundary.intersection(p).area>0]
                    if len(hits)==1:choices[short]=hits[0]
            part=next((s for s in sorted(choices,key=len,reverse=True) if text.startswith(s)
                       and len(text[len(s):].strip())>=2),None)
            if not part:break
            text=text[len(part):].strip()
            poly=choices[part]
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


HINTS={'community':'小区或街区范围 · 请核对实际入口','gate':'出入口 · 请核实通行条件',
       'station':'车站','campus':'学校或园区','industry':'工业园区','hospital':'医疗机构',
       'park':'公园绿地','hotel':'住宿','retail':'商业地点','service':'公共地点',
       'building':'建筑位置','water':'水域'}


def lookup(base,aux,admin,text,detail=None):
    cc=admin.cc
    text={'my':{'吉隆坡双子塔':'petronas twin towers','双子塔':'petronas twin towers'},
          'sg':{'滨海湾金沙':'marina bay sands','新加坡樟宜机场':'singapore changi airport'},
          'vn':{'河内大剧院':'nha hat lon ha noi','滨城市场':'cho ben thanh'}}.get(cc.lower(),{}).get(text,text)
    if cc=='VN':
        text=re.sub(r'^tp hcm ','ho chi minh ',text)
        text=re.sub(r'^tp ','thanh pho ',text)
    needle,boundary=admin.split(text)
    if cc=='MY':
        needle=re.sub(r'^jln ', 'jalan ',needle)
        needle=re.sub(r'^lrg ', 'lorong ',needle)
    if cc=='VN':needle=re.sub(r'^duong ', '',needle)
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
    addresses={}

    def add(ref,name,kind,x,y,road='',number='',postcode='',key=''):
        if not name or not inside(EXTENTS[cc],x,y):return
        if boundary is not None and not shapely.intersects_xy(boundary,x,y):return
        if cc=='CN' and number.isdecimal():number+='号'
        addr=(road+number if cc=='CN' else ' '.join(filter(None,[number,road,postcode])))
        if addr:addresses.setdefault(ref,addr)
        if ref in seen:return
        canonical=key or name
        score=(kind=='stop',canonical!=text,canonical!=needle,canonical not in terms,kind=='station',
               kind not in ('gate','community','address'),not name.startswith(needle),not addr,len(name))
        ranked.append((score,ref,name,kind,x,y,addr))
        seen.add(ref)

    # Try indexed prefixes first, then bounded substring matches for incomplete names.
    terms=list(dict.fromkeys((needle,text)))
    if cc=='CN' and not house:
        compact=re.sub(r'(?<=[一-龥]) +(?=[一-龥])','',needle)
        if compact not in terms:terms.append(compact)
        # Search colloquial residential suffixes only as a fallback. An
        # explicit gate/door number is never normalized to a district centre.
        short=re.sub(r'(?:住宅小区|住宅区|小区)$','',compact)
        if len(short)>=3 and short not in terms:terms.append(short)
    if cc=='CN' and '科技工业园' in needle:terms.append(needle.replace('科技工业园','科技园'))
    postcode=(cc=='SG' and re.fullmatch(r'[0-9]{6}',needle)) or (cc=='MY' and re.fullmatch(r'[0-9]{5}',needle))
    if postcode:
        # A postal code returns only recorded, named addresses, never a postcode centroid.
        for name,kind,ref,x,y,road,num,postal in aux.execute("""SELECT term,kind,ref,x,y,street,house,postcode
                FROM anchors WHERE cc=? AND postcode=? AND kind NOT IN ('place','stop') AND x BETWEEN ? AND ?
                AND y BETWEEN ? AND ? ORDER BY street='',house='',length(term) LIMIT 150""",
                (cc,needle,*window[1:])):
            add(ref,name or ' '.join((num,road)).strip(),kind,x,y,road,num,postal)
        terms=[]
    if detail is not None and not house:
        for term in terms:
            for ref,title,kind,x,y,key in detail.execute("""SELECT p.ref,p.name,p.kind,p.x,p.y,n.term
                    FROM names n JOIN places p ON n.id=p.id
                    WHERE n.cc=? AND n.term>=? AND n.term<? AND p.cc=n.cc
                    AND p.x BETWEEN ? AND ? AND p.y BETWEEN ? AND ?
                    AND p.kind!='water' ORDER BY n.term,n.id LIMIT 96""",
                    (cc,term,term+chr(0x10ffff),west,east,south,north)):
                add(ref,title,kind,x,y,key=key)
    for term in terms:
        for match,params in [('term>=? AND term<?',(term,term+chr(0x10ffff))),
                             ('instr(term,?)>0',(term,))]:
            if match.startswith('instr') and (len(ranked)>=16 or house or term==text and text!=needle
                    or any(s[0][:3] in [(False,False,False),(False,True,False)] for s in ranked)):continue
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
        for term in terms:
            for name,gid,x,y in aux.execute("""SELECT term,gid,x,y FROM roads WHERE cc=? AND x BETWEEN ? AND ?
                    AND y BETWEEN ? AND ? AND gid IS NOT NULL AND term>=? AND term<? LIMIT 240""",(*window,term,term+chr(0x10ffff))):
                add('road'+str(gid),name,'road',x,y)
    result=[]
    if not postcode and text!=needle and any(not item[0][0] and not item[0][1] for item in ranked):
        # Retain exact aliases even if the display title is in another script.
        ranked=[item for item in ranked if not item[0][1] or text in normalize(item[2])]
    for _,ref,name,kind,x,y,addr in sorted(ranked):
        addr=addresses.get(ref,addr)
        xy=[x,y]
        if any(normalize(i['name'])==normalize(name) and km(i['point'],xy)<(1.4 if kind=='road' else .12) for i in result):continue
        region=admin.address(x,y)
        if not addr:
            near=nearby_road(base,cc,x,y,name if kind=='road' else '')
            addr=('路段 · '+(near or '选中后在地图核对')) if kind=='road' else near or '未标明街道，选中后在地图核对'
        if kind=='stop':addr='交通站点 · '+addr
        if kind in HINTS and (ref not in addresses or kind in ('community','gate','station')):addr=HINTS[kind]+' · '+addr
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
            from dev_map_detail import bound
            try:extra=bound(root,pack,digest)
            except (OSError,sqlite3.Error):extra=None
            try:
                items=lookup(base,aux,admin,text,extra)
            finally:
                if extra is not None:extra.close()
    if service.authorize()[0]!=scope:raise ApiError('scope_forbidden',403)
    return dict(items=items,crs='WGS84',country=country)
