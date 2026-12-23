"""Refine weak or overlong matches with independent local OSM address evidence.

A place name can constrain an observed road. It cannot by itself turn a
township, a park or an administrative area into a company destination.
"""
from collections import defaultdict
from dataclasses import dataclass
import json
import re

import shapely

from dev_map_context import abbreviations,china_areas,my_context,_within
from dev_map_index import normalize
from dev_map_layers import coordinates
from dev_map_match import EXTENTS,inside,km,locality
from dev_road_matching import parts,vn_bounds,_separation

REVISION='refine3'
SOURCE='OpenStreetMap · Geofabrik'
CN_ROUTE={'国道':'g','省道':'s','县道':'x','乡道':'y'}
CN_START=r'街道|街办|办事处|开发区|社区|村委会|工业园区?|科技园|工业区|[省市区县乡镇村]|[一二三四五六七八九十\d]+队|[与和]'
MY_START=r'\b(?:jalan|lorong|persiaran|lebuhraya|lebuh|lintang|medan|laluan|susur|lengkok|solok|tingkat) '
VN_WAY=r'(?:quoc lo|tinh lo|duong tinh|dai lo|duong|pho|huong lo|ql|dt)'
VN_ADMIN=r'(?:thi tran|phuong|xa|tp|quan|huyen|ap|thon|tinh|to|khu|ban|tieu khu|cum|ngo|so|kcn|kp|tt|lo|hem|xom|tan|duong vao)\b'


def cn_roads(address):
    """Keep direction suffixes and branch numbers. Do not equate a 街道 with a 街."""
    text=normalize(address)
    terms=set(parts('CN',address))
    for t in list(terms):
        if re.search(re.escape(t)+r'[东西南北中](?:\d+号|段|侧?\d)',text):
            terms.remove(t)
    for part in re.split(r' +',text):
        for start in [0]+[m.end() for m in re.finditer(CN_START,part)]:
            segment=part[start:].removeprefix('自编')
            m=re.match(r'(.{1,12}?(?:大桥|街(?!道)|大道|公路|路|巷|高速|海堤|巷道|胡同|水闸围))([东西南北中](?=\d|段))?',segment)
            if m and len(m[0])>=3 and not re.match(r'[一二三四五六七八九十0-9东西南北]+(?:巷|路|街|支路)',segment[m.end():]):
                terms.add(m[0])
            if re.fullmatch(r'[\u4e00-\u9fff]{2,9}围(?:自编)?\d+号.*',segment):
                terms.add(segment.split('围')[0]+'围')
            directed=re.match(r'(.{2,8}?(?:路|大道)[东西南北])(?=.{2,5}村)',segment)
            if directed:terms.add(directed[1])
        for typ,number in re.findall(r'([gsxy]|国道|省道|县道|乡道)(\d{2,4})(?!\d)',part):
            terms.add(CN_ROUTE.get(typ,typ)+number)
        for number,typ in re.findall(r'(?<!\d)(\d{2,4})(国道|省道|县道|乡道)',part):
            terms.update((CN_ROUTE[typ]+number,number+typ))
    for t in list(terms):
        if t.endswith('大道') and len(t)>=4 and '路口' in address:
            terms.add(t[:-2]+'旅游大道')
        if t.endswith('高速公路'):terms.add(t[:-2])
    return {v for v in terms if len(v)<=22 and not re.search('街道|街办|工业区.*号|村委会',v)
            and not (v.endswith(('路','大道')) and any(v+x in terms for x in '东西南北'))}


def my_roads(address,ends):
    keys=parts('MY',address,ends)
    # A numbered Lorong can be indexed under the neighbourhood plus its number.
    # Require a fully specified building before considering this name ordering.
    branch=re.search(r'\blorong (\d+[a-z]?) ([a-z]{4,})\b',abbreviations(address))
    if branch and re.search(r'\bbangunan ',abbreviations(address)):
        keys.add('jalan '+branch[2]+' '+branch[1])
    for raw in re.split('[,，;\\n]',address):
        line=re.sub(r'\bjal ','jalan ',abbreviations(raw))
        lane=re.fullmatch(r'([a-z ]{4,}) lane (\d+[a-z]?)',line)
        if lane and not keys:keys.add('lorong '+lane[1]+' '+lane[2])
        if not keys and re.fullmatch(r'[a-z ]{4,} quay',line):keys.add(line)
        if not keys and (short:=re.search(r'\blg ([a-z]\d+)\b',line)):keys.add('lorong '+short[1])
        m=re.search(MY_START,line)
        if not m:
            m=re.search(r'([a-z]+(?: [a-z]+)?) road(?: \d{5}|$)',line)
            if m and not keys and ' off ' not in ' '+line:
                keys.update({m[1]+' road','jalan '+m[1]})
            continue
        if line[:m.start()].endswith('off '):break
        way=re.split(r' (?:off |p o box\b|po box\b|\d{5}\b|tingkat |(?:\d+)(?:th|nd|rd|st) floor|'
                     r'kws |kawasan |pusat |taman |mukim |seksyen |sect |lot )',line[m.start():])[0]
        if len(way)>=7:keys.add(way)
        # A distinct typed park or building can start immediately after a street.
        park=re.match(r'(.+) ((?:[a-z]+ ){1,3}(?:business|industrial|commercial) (?:park|centre|estate))$',way)
        if park:keys.add(park[1])
        if way.startswith('jalan persiaran '):keys.add(way[6:])
        break
    for term in list(keys):
        if term.startswith('jalan perindustrian '):
            match=re.fullmatch(r'jalan perindustrian ([a-z]+) (\d{1,3}) ?([a-z]?)',term)
            # Only use the industrial estate abbreviation when the unabbreviated
            # place is repeated separately in the address.
            if match and normalize(address).split().count(match[1])>=2:
                keys.add('jalan p'+match[1][0]+' '+match[2]+match[3])
        if term.startswith('jalan ') and re.search(r'\d+ [a-z]{3,} [a-z]+$',term):
            # The tail must resolve to a separate local place before use.
            keys.add(re.sub(r'(?<=\d) [a-z]{3,} [a-z]+$','',term))
        if term.startswith('jalan ') and ' gunung ' in term:
            head=term.split(' gunung ',1)[0]
            if len(head.split())>=4:keys.add(head)
        keys.add(re.sub(r'(?<=[a-z])(?=\d)', ' ',term))
        keys.add(re.sub(r'(?<=\d) ([a-z])$',r'\1',term))
        keys.add(re.sub(r'\bkelang\b','klang',term))
        keys.add(re.sub(r'\bhj\b','haji',term))
        if re.search(r'\b(?:kampung|taman) [a-z]{4,}',abbreviations(address)) and term.startswith('jalan datuk '):
            keys.add(term.replace('jalan datuk ','jalan ',1))
        keys.add(re.sub(r'\b(?:sri|seri)\b',lambda m:'sri' if m[0]=='seri' else 'seri',term))
        tokens=term.split()
        if len(tokens)>=5 and tokens[-2:]==tokens[-4:-2]:keys.add(' '.join(tokens[:-2]))
    return {k for k in keys if len(k)>=7 and not k.endswith((' jalan',' off'))}


def vn_roads(address):
    keys=set()
    pieces=[normalize(t) for t in re.split(r'[,，;]',address)]
    for i,part in enumerate(pieces):
        # Remove the explicitly labelled floor only. Bare trailing numbers
        # commonly distinguish parallel branches and stay in the road key.
        part=re.sub(r' (?:lau|tang) \d{1,3}[a-z]?$','',part)
        part=part.replace('thanh pho ','tp ').replace('khu pho ','kp ').replace('to dan pho ','tdp ')
        alley=re.search(r'\bngo (\d{1,4})$',part)
        if alley and i+1<len(pieces):
            road=normalize(re.split('[,，;]',address)[i+1].split(' - ')[0])
            if len(road)>=5 and not re.match(VN_ADMIN,road):
                keys.add('ngo '+alley[1]+' duong '+road.removeprefix('duong '))
            continue
        part=re.sub(r'\b(ql|dt)(?=\d)',r'\1 ',part)
        raw=re.search(r'\b'+VN_WAY+r' (.+)',part)
        if raw:
            name=raw[0]
        else:
            numbered=re.match(r'^(?:(?:nha |no |so |so nha ))?\d+[a-z]?(?: \d+[a-z]?)? ([a-z].{4,50})$',part)
            if numbered:name=numbered[1]
            elif i and re.fullmatch(r'(?:(?:no |so |so nha ))?\d+[a-z]?(?: \d+[a-z]?)?',pieces[i-1]):
                name=part
            else:continue
        if not name or (re.match(VN_ADMIN,name) and not name.startswith('tinh lo ')) or re.match(r'(?:kdc|kdt|tdp|thon|khom|ccn)\b',name):continue
        name=re.sub(r'^(quoc lo|tinh lo|duong tinh) so ',r'\1 ',name)
        route=re.fullmatch(r'(quoc lo|duong tinh|tinh lo|ql|dt) (\d{1,4}[a-z]?)',name)
        if route:
            types=('quoc lo','ql') if route[1] in ('quoc lo','ql') else ('duong tinh','tinh lo','dt')
            keys.update(typ+' '+route[2] for typ in types)
            keys.add(types[-1]+route[2])
            continue
        simple=re.sub(r'^(duong|pho) ','',name)
        if re.fullmatch(r'(?:[12]?\d|3[01]) (?:1[012]|0?[1-9])',simple):
            day,month=simple.split()
            keys.add('duong '+day+' thang '+str(int(month)))
        if len(simple)>=4:keys.update((simple,'duong '+simple,'pho '+simple))
        keys.add(name)
    return {k for k in keys if 4<=len(k)<=70 and not k.isdecimal()}


def road_terms(cc,address,ends=()):
    if cc=='CN':return cn_roads(address)
    if cc=='MY':return my_roads(address,ends)
    if cc=='VN':return vn_roads(address)
    return parts(cc,address)


def compatible_address(primary,other):
    """An additional current record may supply context for the same premises."""
    if not primary or not other or normalize(primary)==normalize(other):return False
    post=lambda a:set(re.findall(r'\b\d{5}\b',a))
    if post(primary) and post(other) and post(primary).isdisjoint(post(other)):return False
    def numbered_parts(a):
        fields=[abbreviations(t) for t in a.split(',')]
        for i,field in enumerate(fields):
            if re.match(MY_START,field):
                return fields[:i+1] if i and re.search(r'\d',fields[0]) else None
        return None
    original=numbered_parts(primary)
    return bool(original and original==numbered_parts(other))


@dataclass
class Scope:
    cc:str
    shapes:list
    hints:list
    postal:list
    terms:set
    fine:bool

    def inside(self,x,y):
        return inside(EXTENTS[self.cc],x,y) and _within(self.shapes,x,y)


def context(db,areas,refs,row,address):
    cc=row['country'].upper()
    sh=[];hints=[];post=[];ends=set();fine=False
    if cc=='CN':
        city=row['city']
        # Historical administrative spelling is used only if its modern name
        # has an unambiguous polygon inside the stated municipality.
        addr=normalize(address).removeprefix('广东省').removeprefix(city)
        m=re.match('([一-龥]{2,4}?)(新区|县|区|市)?([一-龥]{1,6}?(镇|街道|街))',addr)
        sh,fine=china_areas(areas,city,address)
        if city and m and not fine:
            variant=m[1]+'区'+addr[m.start(3):]
            trial,ok=china_areas(areas,city,variant)
            if len(trial)>len(sh) and (ok or m[2] in ('县','新区')):sh,fine=trial,ok
    elif cc=='MY':
        sh,hints,ends,post,_=my_context(db,areas,address,refs)
        hints=hints or locality(cc,address,refs)
    elif cc=='VN':
        sh=vn_bounds(areas,address)
        hints=locality(cc,address,refs)
        if sh:hints=[(p,d) for p,d in hints if _within(sh[:1],*p)]
        fine=len(sh)>1
    return Scope(cc,sh,hints,post,road_terms(cc,address,ends),fine)


def chunks(cc,address):
    if cc=='CN':
        text=normalize(address)
        for part in re.findall(r'[一-龥0-9a-z]{3,}',text):
            for offset in [0]+[m.end() for m in re.finditer(CN_START+'|国道|省道|县道|乡道|路|大道|高速|厂区',part)]:
                for size in range(3,min(17,len(part)-offset)+1):yield part[offset:offset+size]
            for m in re.finditer(r'(?:路|大道)[东西南北]([一-龥]{2,5}村)',part):yield m[1]
            for sub in re.finditer(r'([\u4e00-\u9fff]{2,4})段',part):
                yield sub[1]+'村'
                if len(sub[1])==4 and sub[1][:2]+'区' in text:yield sub[1][2:]+'村'
    else:
        for part in re.split('[,，;\\n]',address):
            words=(abbreviations(part) if cc=='MY' else normalize(part)).split()
            for i in range(len(words)):
                for size in range(1,min(10,len(words)-i)+1):
                    name=' '.join(words[i:i+size])
                    if len(name)>=7:yield name


def observations(aux,scope,row,address,areas=None):
    cc=scope.cc
    label=normalize(row['name'])
    words=set(chunks(cc,address))|{label}
    wards=set()
    if cc=='VN' and areas is not None and (scope.shapes or scope.hints) and not re.search(r'\bkm *\d',normalize(address)):
        for piece in re.split(r'[,;]',address):
            m=re.fullmatch(r'(?:p|phuong|xa) ([a-z]{2,} [a-z ]{2,})',normalize(piece))
            if m:wards.add(m[1])
        words.update(wards)
    if len(words)>1500:return []
    usable=[]
    for rec in aux.execute("""SELECT term,kind,ref,x,y,span,street,house,postcode FROM anchors
            WHERE cc=? AND term IN (SELECT value FROM json_each(?))""",(cc,json.dumps(sorted(words)))):
        name,kind,ref,x,y,span,street,house,postcode=rec
        if not scope.inside(x,y) or name in scope.terms:continue
        if span>2800 or not name:continue
        if name==label and kind in ('industry','building','poi') and len(name)>=8:
            usable.append(rec)
            continue
        if cc=='CN':
            if len(name)<3 or name in ('工业区','工业园','产业园','科技园','开发区','高新区','村委会','水泥厂','搅拌站','混凝土','工业园区','办公楼','中国石化'):continue
            if re.fullmatch(r'(?:[a-z0-9一二三四五六七八九十]+[栋号层楼]|.*(?:街道|镇|县|市|新区))',name):continue
            if kind=='stop' and not name.endswith(('路口','路交叉口','养护中心','队','村','社区','工业园','工业区','学校','码头')):continue
            if kind=='place' and not name.endswith(('村','社区','工业区','工业园','产业园','自然村')):continue
            if kind not in ('place','stop') and not (name.endswith((
                    '村','队','工业区','厂','园','大厦','小区','社区','物流中心','商业中心','广场','学校','中心','大桥','码头')) or len(name)>=6):continue
        elif cc=='MY':
            estate_city=kind=='place' and len(name)>=8 and any(
                abbreviations(part).startswith(name+' ') and abbreviations(part)[len(name)+1:] in {
                    abbreviations(x) for x in address.split(',')} for part in address.split(','))
            if not estate_city and not re.search(r'\b(?:taman|kampung|perindustrian|kawasan|perusahaan|bandar|industrial|wisma|menara|'
                             r'plaza|square|complex|garden|park|centre|kompleks|bangunan|court|gateway|solaris|club|'
                             r'estate|business|pusat|industri|tower|building|utama|jaya|gunung|tanah|medan)\b',name) and not (
                             kind=='place' and len(name)>=8 and re.search(r'\b'+re.escape(name)+r' \w+$',abbreviations(address.split(',')[0]))):continue
            if len(name)<8 or name in ('bandar baru','kampung baru','kawasan perindustrian','pusat komersial',
                                       'taman perindustrian','taman sri','petaling jaya','industrial park',
                                       'industrial estate','business park','west tower','east tower','kawasan industri'):continue
            if not estate_city and kind not in ('building','industry') and not re.search(r'(?:^| )'+re.escape(name)+r'(?:$| \d{5}\b| (?:off |lot |\d+ |no |jalan |kampung |mukim |'
                             r'kawasan |taman |bandar |seksyen |section |commercial |industrial ))',
                             abbreviations(address)) and not any(abbreviations(t).endswith(name) for t in address.split(',')):
                continue
        elif cc=='VN':
            if name in wards and kind=='place' and span<500 and areas.db.execute(
                    "SELECT 1 FROM places WHERE name=? AND ref=? AND kind='settlement'",(name,ref)).fetchone():
                usable.append((name,'ward',*rec[2:]))
                continue
            if not re.match(r'^(?:toa nha|cao oc|nha may|khu cong nghiep|cum cong nghiep|khu do thi|khu dan cu|thon|ap|ban|khom) .{3}',name):continue
            if re.search(r'\b'+re.escape(name)+r' (?:[0-9]|i{1,3}\b|[a-z]$)',normalize(address)):continue
        else:
            if not re.search(r'\b(?:park|centre|center|building|industrial|techpark|factory)\b',name):continue
        if cc=='MY' and abbreviations(address).count(name)==1 and any(
                term.endswith(' '+name) and len(term.split())<=len(name.split())+1 for term in scope.terms):continue
        usable.append(rec)
    return usable


def geometry(db,aux,s):
    """Join only public roads to the same pack's geometry. Keep raw hits for diagnostics."""
    raw=set();in_area=set();found=defaultdict(dict)
    if not s.terms or len(s.terms)>160:return found,raw,in_area
    rows=aux.execute("""SELECT term,field,gid,way,x,y FROM roads
         WHERE cc=? AND term IN (SELECT value FROM json_each(?))""",(s.cc,json.dumps(sorted(s.terms)))).fetchmany(6001)
    if len(rows)>6000:return found,{'many'},{'many'}
    for name,field,gid,way,x,y in rows:
        raw.add(name)
        if gid is None:
            if s.inside(x,y):in_area.add(name)
            continue
        source=db.execute("SELECT ref,points FROM geometry WHERE cc=? AND id=? AND kind='road'",(s.cc,gid)).fetchone()
        if not source or source[0]!='w'+str(way):continue
        pts=coordinates(source[1])
        for poly in s.shapes:
            if not pts:break
            pts=[p for p,ok in zip(pts,shapely.intersects_xy(poly,*zip(*pts))) if ok]
        for p in pts:
            if not inside(EXTENTS[s.cc],*p):continue
            in_area.add(name)
            found[name].setdefault(p,(source[0],gid,field))
    return dict(found),raw,in_area


def as_road(name,point,record,evidence,span,anchor=None):
    ref,gid,tag=record
    result=dict(lon=point[0],lat=point[1],precision='street',verified=False,crs='WGS84',matched=name,
                source=SOURCE,source_id=ref,road_id=gid,span_m=round(1000*span),alias=tag,evidence=evidence)
    if anchor:
        result.update(supporting_feature=anchor[2],supporting_name=anchor[0])
    return result


def single(candidates):
    if not candidates:return None
    if len(candidates)>1 and _separation([(q['lon'],q['lat']) for q in candidates])>.45:return None
    return min(candidates,key=lambda q:(q['span_m'],-len(q['matched']),q['matched'],q['source_id']))


def anchored(s,roads,anchors):
    choices=[]
    for name,points in roads.items():
        for marker in anchors:
            term,kind,ref,x,y,span,st,number,code=marker
            if term==name or name in term:continue
            if s.cc=='CN' and '旅游大道' in name and not term.endswith('路口'):continue
            # A stop label can confirm a stated junction, but never supplies
            # the destination. Select only a nearby vertex of the named way.
            if kind=='stop':cap=.18 if not term.endswith(('村','队')) else .65
            elif kind=='ward':cap=.25
            elif kind=='place':cap=.85
            elif kind in ('industry','building','poi','label','entrance'):cap=.65
            else:continue
            if st and st not in s.terms and name not in st:continue
            if s.cc=='MY' and s.postal and not any(km((x,y),pt)<=2.5 for pt in s.postal):continue
            if s.cc=='MY' and s.hints and not any(km((x,y),pt)<=d for pt,d in s.hints):
                # A repeated suburb may be a homonym. Ignore a distant
                # gazetteer hint only when a specific building and road agree.
                if kind!='building' or not re.match('wisma |menara |bangunan |plaza ',term):continue
            if s.cc=='VN' and s.hints and not any(km((x,y),pt)<=d for pt,d in s.hints):continue
            if kind=='ward' and not (s.fine or any(km((x,y),pt)<=12 for pt,d in s.hints)):continue
            nearby={pt:km(pt,(x,y)) for pt in points if abs(pt[0]-x)<.014 and abs(pt[1]-y)<.014}
            if not nearby or min(nearby.values())>cap:continue
            chosen=min(nearby,key=lambda p:(nearby[p],p))
            radius=max(.14,min(.85,span/2000+.15+nearby[chosen]))
            bound=_separation([p for p in points if km(chosen,p)<=radius])
            rank=3 if kind in ('building','poi','industry') else 2 if kind=='label' else 1
            choices.append((rank,as_road(name,chosen,points[chosen],'landmark_road',bound,marker)))
    if choices:
        best=max(score for score,v in choices)
        choices=[v for score,v in choices if score==best]
    return single(choices)


def junction(roads,preferred=''):
    # Intersections of two references on the same way are not crossings.
    hits=[]
    for name,points in roads.items():
        if preferred and name!=preferred:continue
        for other,second in roads.items():
            if name==other or name in other or other in name:continue
            if '高速' in name and '高速' not in other:continue
            if {v[0] for v in points.values()} & {v[0] for v in second.values()}:continue
            shared=points.keys() & second.keys()
            if shared and _separation(shared)>.45:continue
            if shared:
                for pt in shared:
                    hits.append(as_road(name,pt,points[pt],'crossing',_separation(shared),(other,'',second[pt][0])))
            else:
                # An explicit address crossing can be grade-separated. Only
                # a tight pair of actual, distinct ways can locate its vicinity.
                vertices=list(second)
                tree=shapely.STRtree(shapely.points(vertices))
                near=[]
                for p in points:
                    q=vertices[tree.nearest(shapely.Point(p))]
                    distance=km(p,q)
                    if distance<.055:near.append((distance,p,q))
                if not near or _separation([p for _,p,q in near])>.35:continue
                d,p,q=min(near)
                hits.append(as_road(name,p,points[p],'crossing_nearby',
                         max(d,_separation([v for _,v,_ in near])),(other,'',second[q][0])))
    return single(hits)


def bounded(s,roads):
    choices=[]
    for name,values in roads.items():
        if s.cc=='CN':
            if len(s.shapes)<2 or '旅游大道' in name:continue
            if re.fullmatch(r'[gsxy]\d+|\d+[国省县乡]道',name) and not s.fine:continue
        elif s.cc in ('MY','VN'):
            if not (s.fine or s.hints or s.postal):continue
            if s.cc=='MY' and re.fullmatch(r'(?:jalan|lorong) (?:\d+|besar|utama)',name):continue
        pts=list(values)
        # Area checks only eliminate roads. No marker is placed on a city or
        # postcode. A run of a long road cut off by a radius is not evidence.
        if s.hints and not s.fine:
            local=[pt for pt in pts if all(km(pt,c)<min(d,14) for c,d in s.hints)]
            if not local:continue
            if len(local)<len(pts) and min(km(pt,c) for pt in pts for c,_ in s.hints)>8:continue
            pts=local
        if not pts:continue
        span=_separation(pts)
        directional=s.cc=='CN' and len(s.shapes)>=2 and re.search('(路|大道)[东西南北]$',name)
        if span>(3.5 if s.fine or directional else 2.5):continue
        if len(pts)==1 and len(values)>1:continue
        if s.cc=='MY' and s.postal and not any(km(pt,q)<2.5 for pt in pts for q in s.postal):continue
        if s.cc=='MY' and not s.hints and not s.postal:continue
        xs=sorted(x for x,y in pts);ys=sorted(y for x,y in pts)
        med=(xs[len(xs)//2],ys[len(ys)//2])
        chosen=min(pts,key=lambda p:(km(p,med),p))
        choices.append(as_road(name,chosen,values[chosen],'road_alias',span))
    return single(choices)


def choose(s,roads,anchors,current,is_junction):
    preferred=current.get('matched','') if current and current.get('precision')=='street' else ''
    result=junction(roads,preferred) if is_junction else None
    if result is None and not is_junction:result=anchored(s,roads,anchors)
    if result is None and not is_junction:
        result=bounded(s,roads)
    if current and result:
        prior=(current['lon'],current['lat'])
        if current.get('precision')!='street' and km(prior,(result['lon'],result['lat']))>1.5:
            if (current.get('precision')!='locality' or not s.fine or s.inside(*prior)
                    or result['evidence']!='landmark_road'):return None
        if current.get('precision')=='street' and (result['evidence']=='road_alias' or
                result['span_m']>=current.get('span_m',0) or result['matched']!=current['matched']):return None
    return result


def numbered_way(aux,s,roads,address,current):
    """A local number range can constrain a road, never synthesize a door.

    Both bracketing addresses must be on the named street, in the same
    locality, and close to one another and to the selected real vertex.
    """
    if s.cc not in ('VN','SG') or not roads:return None
    parsed=re.match(r'^(?:(?:no|so|so nha) *)?(\d{1,5})(?:[a-z])? ',normalize(address))
    if not parsed:return None
    target=int(parsed[1])
    results=[]
    for name,pts in roads.items():
        if current and current['precision']=='street' and current.get('matched')!=name:continue
        if not re.search(r'\b'+re.escape(re.sub('^(?:pho|duong) ','',name))+r'\b',normalize(address)):continue
        alternatives={name}
        if s.cc=='VN':alternatives.add(name.removeprefix('duong '))
        nums=defaultdict(set)
        for number,x,y in aux.execute("""SELECT house,x,y FROM anchors WHERE cc=? AND street!=''
             AND street IN (SELECT value FROM json_each(?)) AND house!=''""",
             (s.cc,json.dumps(sorted(alternatives)))):
            if not (number.isdecimal() and len(number)<=6 and s.inside(x,y)):continue
            if s.hints and any(km((x,y),p)>d for p,d in s.hints):continue
            n=int(number)
            if n%2==target%2 and abs(n-target)<=70:nums[n].add((x,y))
        lo=max((n for n in nums if n<target),default=None)
        hi=min((n for n in nums if n>target),default=None)
        if not lo or not hi or hi-lo>72:continue
        pair=nums[lo]|nums[hi]
        gap=_separation(pair)
        if not .015<=gap<=.42:continue
        # Minimax over observed road vertices. No interpolation of house positions.
        vertex=min(pts,key=lambda p:(max(km(p,q) for q in pair),p))
        if max(km(vertex,q) for q in pair)>gap+.075:continue
        if min(km(vertex,q) for q in pair)>.28:continue
        item=as_road(name,vertex,pts[vertex],'house_range',gap)
        item['supporting_name']=f'{lo}–{hi}'
        results.append(item)
    return single(results)


def building(areas,s,anchors,address):
    """A named, compact building needs its own label and street/locality confirmation."""
    text=normalize(address)
    matches=[]
    for n,kind,ref,x,y,span,street,number,code in anchors:
        if kind!='building' or span>300 or not street or not ref.startswith('w'):continue
        if not re.match(r'^(wisma|menara|bangunan|plaza|toa nha|cao oc) .{3}',n):continue
        if n not in text or re.search(r'\b'+re.escape(n)+r' (?:[0-9]|i{1,3}\b)',text):continue
        if s.terms and street not in s.terms:continue
        if number and not re.search(r'\b'+re.escape(number)+r'\b',text):continue
        if s.hints and not any(km((x,y),h)<12 for h,d in s.hints):continue
        if not (s.shapes or s.hints) or not (street in s.terms or s.shapes and s.hints):continue
        if not areas.db.execute("SELECT 1 FROM places WHERE kind='building' AND ref=? AND name=? AND road=?",
                                 (ref,n,street)).fetchone():continue
        matches.append(dict(lon=x,lat=y,source=SOURCE,source_id=ref,crs='WGS84',verified=False,
                            precision='place',matched=n,evidence='named_building',span_m=span,supporting_name=street))
    return matches[0] if len(matches)==1 else None


def property_point(frontage,s,anchors,row):
    """Only a uniquely named physical company polygon with independent local road evidence."""
    if frontage is None or s.cc!='CN' or not s.fine or len(s.shapes)<2:return None
    name=normalize(row['name'])
    if len(name)<9 or not name.endswith(('有限公司','分公司')):return None
    selected=[m for m in anchors if m[0]==name and m[1] in ('building','industry') and m[2].startswith('w')]
    if len(selected)!=1:return None
    label,kind,ref,x,y,span,st,number,code=selected[0]
    if not 0<span<=500 or (st and st not in s.terms):return None
    proof=frontage.execute("SELECT road,metres FROM frontage WHERE ref=? AND metres<=20",(ref,)).fetchone()
    if not proof:return None
    return dict(lon=x,lat=y,source=SOURCE,source_id=ref,crs='WGS84',verified=False,
                precision='company_place',matched='企业全名、镇街与相邻道路相符',span_m=span,
                evidence='company_footprint',supporting_feature=proof[0])


def refine(db,aux,areas,refs,row,address,current,frontage=None):
    cc=row['country'].upper()
    s=context(db,areas,refs,row,address)
    if cc=='CN' and not s.shapes:return None,'ambiguous'
    anchors=observations(aux,s,row,address,areas)
    roads,raw,local=geometry(db,aux,s)
    if not current or current['precision']!='street':
        specific=building(areas,s,anchors,address) or property_point(frontage,s,anchors,row)
        if specific and (not current or km((specific['lon'],specific['lat']),(current['lon'],current['lat']))<=1.5):
            return specific,specific['evidence']
    if not current or current['precision']=='street':
        ranged=numbered_way(aux,s,roads,address,current)
        if ranged and (not current or ranged['span_m']<current.get('span_m',0)):return ranged,'house_range'
    cross=cc=='CN' and bool(re.search('交汇|交叉|连接处|与.+路口',address))
    result=choose(s,roads,anchors,current,cross)
    if result:return result,result['evidence']
    other=row.get('_address_context')
    if cc=='MY' and compatible_address(address,other):
        alt=context(db,areas,refs,row,other)
        alt.terms.intersection_update(s.terms)
        if alt.terms and alt.hints:
            secondary,_,_=geometry(db,aux,alt)
            corroborated=anchored(alt,secondary,observations(aux,alt,row,other,areas))
            if corroborated and not current and s.inside(corroborated['lon'],corroborated['lat']):
                corroborated['evidence']='source_context'
                return corroborated,'source_context'
    if not s.terms:return None,'address'
    if not raw:return None,'raw_missing'
    if not local:return None,'area_conflict'
    if not roads:return None,'index'
    return None,'ambiguous'
