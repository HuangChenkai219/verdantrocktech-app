"""Evidence levels shared by the r67 replay, map and router."""
import math
import json
import re
from collections import defaultdict
from dev_map_index import normalize
from dev_map_layers import coordinates
from dev_map_match import EXTENTS,inside,km,locality
from dev_map_context import abbreviations,china_areas,my_context,_within
from dev_road_index import road_key


def level(db,places,row,point,frontage=None):
    """The point remains approximate unless its own evidence supports a finer class."""
    cc=row['country'].upper()
    x,y=point.get('lon'),point.get('lat')
    if not (point.get('crs')=='WGS84' and point.get('source') and cc in EXTENTS
            and all(type(v) in (int,float) and math.isfinite(v) for v in (x,y))
            and inside(EXTENTS[cc],x,y)):return None
    precision=point.get('precision')
    if point.get('verified') and precision=='manual':return 'verified'
    ref,term=point.get('source_id'),point.get('matched')
    if not ref or not term or db is None:return None
    if precision=='address':
        # Original street + house matches, including those disambiguated by
        # a same-object building name in the supplementary index.
        if ' · ' in term and places:
            label,street=term.split(' · ',1)
            result=places.db.execute("""SELECT x,y FROM places WHERE name=? AND road=? AND ref=?
                AND number<>''""",(label,street,ref)).fetchone()
        else:
            result=db.execute("""SELECT g.x,g.y FROM terms t JOIN geometry g ON t.feature=g.id
                WHERE t.cc=? AND t.term=? AND t.kind='address' AND t.house<>'' AND g.ref=?""",
                (cc,term,ref)).fetchone()
        if result and km(result,(x,y))<.005:return 'address'
    if precision=='street':
        if point.get('span_m',0)>5000:return None
        if point.get('road_id'):
            way=db.execute("SELECT points FROM geometry WHERE id=? AND cc=? AND ref=? AND kind='road'",
                           (point['road_id'],cc,ref)).fetchone()
        else:
            way=db.execute("""SELECT g.points FROM terms t JOIN geometry g ON t.feature=g.id
                   WHERE t.cc=? AND t.term=? AND t.kind='street' AND g.ref=? AND g.kind='road'""",
                   (cc,term,ref)).fetchone()
        if way and way[0] and any(km((x,y),pt)<.003 for pt in coordinates(way[0])):return 'road'
    if not places:return None
    if precision=='place':
        result=places.db.execute("""SELECT x,y FROM places WHERE name=? AND ref=? AND kind='building'""",
                                 (term,ref)).fetchone()
        if result and km(result,(x,y))<.005 and term in normalize(point['address']):return 'building'
    if precision=='company_place':
        if frontage is not None and cc=='CN' and point.get('evidence')=='company_footprint':
            # Re-read both the named object and the footprint/road relation.
            # Do not promote a similarly named settlement or district centre.
            feature=places.db.execute("""SELECT x,y FROM places WHERE ref=? AND name=?
                AND kind IN ('industry','building')""",(ref,normalize(row['name']))).fetchone()
            road=frontage.execute('SELECT road FROM frontage WHERE ref=? AND metres<=20',(ref,)).fetchone()
            if feature and road and road[0]==point.get('supporting_feature') and km(feature,(x,y))<.005:
                return 'building'
            return None
        result=places.db.execute("""SELECT x,y,road FROM places WHERE name=? AND ref=?
             AND kind='industry' AND road<>''""",(normalize(row['name']),ref)).fetchone()
        if result and km(result[:2],(x,y))<.005 and result[2] in normalize(point['address']):return 'building'
    return None


MY_ROAD=re.compile(r'\b(?:jalan|lorong|lebuhraya|lebuh|persiaran|medan|lintang|laluan|susur|solok|lengkok|leboh|jalanraya) ')
MY_END=re.compile(r' (?:\d{5}\b|taman |kampung |kawasan |mukim |pusat |kompleks |lot |off |seksyen |section |bandar |industrial (?:area|estate|park))')


def parts(cc,address,ends=()):
    keys=set()
    if cc=='CN':
        text=normalize(address)
        for phrase in re.findall(r'[一-龥0-9a-z]+',text):
            starts=[0]+[m.end() for m in re.finditer(
                r'省|市|县|区|镇|乡|街道|街办|村委会|社区|村|大道|路|街(?!道)|产业园|工业园|科技园|'
                r'[一二三四五六七八九十0-9]+队|(?<=镇)[一二三四五六七八九十]+坊|办事处|工业集中地|交汇处|与',phrase)]
            for start in starts:
                tail=phrase[start:start+22].removeprefix('与')
                for m in re.finditer(r'大道|公路|路|街(?!道)|巷|国道|省道|县道|大街|环线|高速',tail):
                    road=tail[:m.end()]
                    # Never use a parent street instead of a parallel, numbered or
                    # directional branch. Administrative 街道 is not a street.
                    if len(road)<3 or re.match(r'[一二三四五六七八九十0-9东西南北]+(?:巷|路|街|支路)',tail[m.end():]):continue
                    if road.endswith('街') and re.match(r'.{1,6}(村|社区|街|路)',tail[m.end():]):continue
                    keys.add(road)
                for m in re.finditer(r'(?:[gsx]|国道|省道|县道)\d{2,4}(?!\d)',tail):
                    if not m.start():keys.add(m[0])
        return keys
    for piece in re.split(r'[,;，；\n]',address):
        text=abbreviations(piece) if cc=='MY' else road_key(cc,piece)
        if cc=='SG':
            value=re.sub(r'^\d+[a-z]?(?: \d+[a-z]?)? ','',road_key(cc,piece.split('#')[0]))
            if len(value)>5:keys.add(value)
            road=re.match(r'^(.+? (?:road|avenue|crescent|street|drive|way|lane|boulevard)(?: \d+[a-z]?)?)(?: |$)',value)
            if road:keys.add(road[1])
        elif cc=='MY':
            for m in MY_ROAD.finditer(text):
                # The first numbered street is the premises. An "off" or
                # following artery is only an access hint, never its substitute.
                if keys or text[:m.start()].endswith('off '):continue
                name=m[0]+MY_END.split(text[m.end():],maxsplit=1)[0]
                if name.endswith(' '):continue
                if len(name)>6:keys.add(name)
                for end in ends:
                    if name.endswith(' '+end):
                        shortened=name[:-len(end)-1]
                        if len(shortened)>7 and not re.search(r'[-–—]\s*'+re.escape(end)+r'\b',piece,re.I):
                            keys.add(shortened)
            if not keys and not text.startswith('off ') and text.endswith((' road',' highway',' street')):
                keys.add(re.sub(r'^(?:no )?\d+[a-z]? ','',text))
        elif cc=='VN':
            text=text.replace('thanh pho ','tp ').replace('khu pho ','khu_pho ')
            text=re.sub(r'\b(quoc lo|tinh lo) so (?=\d)',r'\1 ',text)
            # Keep numbered roads intact. Recognize either a road-type marker
            # or a genuine address number, not a city/province fragment.
            marked=re.search(r'\b(duong|pho|quoc lo|tinh lo|dai lo|huong lo|duong so) (.+)$',text)
            numbered=re.fullmatch(r'(?:so |nha so |no )?\d{1,5}[a-z]?(?: \d{1,4}[a-z]?)? (.{4,46})',text)
            if not marked and not numbered:continue
            name=marked[0] if marked else numbered[1]
            if name.startswith(('phuong ','khu ','ngo ','hem ','to ','thon ','xa ','tp ','quan ','huyen ','tinh ','lo ')):continue
            if not marked and not re.match(r'[a-z]',name):continue
            keys.add(name)
            simple=re.sub(r'^(?:duong|pho) ','',name)
            if len(simple)>=5 and not simple.startswith(('so ','vao ')):
                keys.update((simple,'duong '+simple,'pho '+simple))
    return {k for k in keys if 4<=len(k)<=75}


def better_point(current,candidate):
    if not current:return candidate
    if not candidate or current.get('verified') or current.get('precision') not in ('locality','place','postal'):
        return current
    if (candidate['precision']=='street' and
            km((candidate['lon'],candidate['lat']),(current['lon'],current['lat']))<=1.5):
        return candidate
    return current


def vn_bounds(places,address):
    """Use an explicit, named province and optionally the ward inside it.
    Missing or historical boundaries never create a synthetic position."""
    names=[]
    for piece in reversed(re.split(r'[,;]',address)[-4:]):
        raw=normalize(piece)
        core=re.sub(r'^(?:tinh |tp |thanh pho )','',raw)
        core={'hcm':'ho chi minh','hcmc':'ho chi minh','tphcm':'ho chi minh',
              'hanoi':'ha noi','hn':'ha noi','ha noi city':'ha noi'}.get(core,core)
        if len(core)<3:continue
        region=places.find([raw,'thanh pho '+core,'tinh '+core,core+' province'],{4})
        if region is not None:
            names.append(region);break
    if names:
        for piece in re.split(r'[,;]',address):
            key=re.sub('^p ','phuong ',normalize(piece))
            if not key.startswith(('phuong ','xa ','thi tran ')):continue
            local=places.find([key],{6,8},names)
            if local is not None:
                names.append(local);break
    return names


def segment_scope(db,areas,refs,cc,address,city):
    """Collect independent address constraints before querying a named way."""
    shapes=[];hints=[];ends=set();post=[];fine=False
    if cc=='CN':
        if not city:return None
        shapes,fine=china_areas(areas,city,address)
        hints=locality(cc,address,refs)
        if not shapes and not hints:return None
    if cc=='MY':
        shapes,hints,ends,post,_=my_context(db,areas,address,refs)
        if not hints:hints=locality(cc,address,refs)
        if not hints and not post:return None
    if cc=='VN':
        shapes=vn_bounds(areas,address)
        hints=locality(cc,address,refs)
        # A same-named ward in a different province must not defeat an
        # explicit province plus a concordant town/district in the address.
        if shapes:
            local=[(pt,limit) for pt,limit in hints if _within(shapes,*pt)]
            if local:hints=local
        fine=len(shapes)>1
        if not hints and not shapes:return None
    return shapes,hints,ends,post,fine


def _separation(points):
    return km((min(x for x,y in points),min(y for x,y in points)),
              (max(x for x,y in points),max(y for x,y in points)))


def neighbourhoods(areas,shapes,address):
    """A missing 社区 suffix may separate a neighbourhood from a street.

    Require a unique local place in the containing town or district. The
    place is used solely to narrow a road, never as the resulting position.
    """
    if not shapes:return {}
    candidates=defaultdict(set)
    for m in re.finditer(r'(?:开发区|街道|镇|街办|办事处)([一-龥]{2,14}(?:大道|路|街|巷))',normalize(address)):
        both=m[1]
        for split in range(2,min(7,len(both)-2)):
            local=both[:split]
            if re.search('街道|路|大道|园|村|镇|区',local):continue
            road=both[split:]
            candidates[local].add(road)
            candidates[local+'社区'].add(road)
    if not candidates:return {}
    nearby=defaultdict(set)
    exact=defaultdict(set)
    for name,x,y in areas.db.execute("""SELECT name,x,y FROM places WHERE kind='settlement'
            AND name IN (SELECT value FROM json_each(?))""",(json.dumps(sorted(candidates)),)):
        if _within(shapes,x,y):
            for road in candidates[name]:
                nearby[road].add((x,y))
                if name+road in normalize(address):exact[road].add((x,y))
    for road,points in exact.items():
        if _separation(nearby[road])<1.5:nearby[road]=points
    return {k:sorted(points) for k,points in nearby.items() if _separation(points)<.5}


def match_segment(db,roads,areas,refs,row,address,prior):
    """Disambiguate road geometry. Neither a locality nor a postcode is a result.

    Only vertices of named OSM ways are returned. A junction requires an actual
    shared vertex. A named area narrows the choice, never supplies the point.
    """
    cc=row['country'].upper()
    city=row.get('city','')
    scope=segment_scope(db,areas,refs,cc,address,city)
    if not scope:return None
    shapes,hints,ends,post,fine=scope
    keys=parts(cc,address,ends)
    anchors=neighbourhoods(areas,shapes,address) if cc=='CN' and not prior else {}
    keys.update(anchors)
    if not keys or len(keys)>160:return None
    box=EXTENTS.get(city,EXTENTS[cc])
    prior_xy=(prior['lon'],prior['lat']) if prior is not None else None
    by_name=defaultdict(dict)
    # Use the alias database to identify rows. The road shape is always read
    # from the unchanged, signed-market geography index.
    query='SELECT term,gid,attribute FROM names WHERE cc=? AND term IN (SELECT value FROM json_each(?))'
    lookups=roads.execute(query,(cc,json.dumps(sorted(keys)))).fetchmany(4501)
    if len(lookups)>4500:return None
    if cc=='MY':
        # A road's own suffix is not a second, independent town observation.
        keys={k for k in keys if not any(other.startswith(k+' ') and
              other[len(k)+1:] not in ends for other in keys)}
    junction=cc=='CN' and bool(re.search('交汇|路口|交叉|连接处|与.+路',address))
    import shapely
    for term,gid,attr in lookups:
        if term not in keys:continue
        if cc=='MY' and re.fullmatch(r'(?:jalan|lorong|lebuh) \d{1,3}',term) and not (post and prior):continue
        if cc=='MY' and attr=='old_name' and not post and not prior:continue
        if cc=='VN' and attr=='old_name' and not fine and not prior:continue
        if cc=='CN' and attr=='ref' and not (junction or prior or fine or len(shapes)>1):continue
        data=db.execute("""SELECT ref,label,points,x1,x2,y1,y2 FROM geometry
          WHERE id=? AND cc=? AND kind='road'""",(gid,cc)).fetchone()
        if not data:continue
        ref,label,blob,x1,x2,y1,y2=data
        if x1>box[2] or x2<box[0] or y1>box[3] or y2<box[1]:continue
        points=coordinates(blob)
        for polygon in shapes:
            if not points:break
            flags=shapely.intersects_xy(polygon,*zip(*points))
            points=[pt for pt,ok in zip(points,flags) if ok]
        for xy in points:
            if not inside(box,*xy):continue
            if prior_xy and km(prior_xy,xy)>1.5:continue
            if term in anchors and any(km(pt,xy)>1.2 for pt in anchors[term]):continue
            if any(km(pt,xy)>distance for pt,distance in hints):continue
            if post and not any(km(xy,pt)<=2.5 for pt in post):continue
            by_name[term].setdefault(xy,(ref,gid,attr,label))
    if not by_name:return None
    crossings=set()
    if junction:
        seen={}
        for mapping in by_name.values():
            for point,(ref,*_) in mapping.items():
                if point in seen and seen[point]!=ref:crossings.add(point)
                seen[point]=ref
        if crossings and _separation(crossings)>.45:return None
    ranked=[]
    for term,matching in by_name.items():
        if not matching:continue
        evidence='bounded_road'
        if crossings:
            allowed=crossings.intersection(matching)
            if not allowed:continue
            evidence='junction'
        elif prior_xy:
            allowed=set(matching)
            evidence='site_road'
        elif term in anchors:
            allowed=set(matching)
            evidence='neighbourhood_road'
        else:
            allowed=set(matching)
        span=_separation(allowed)
        # A road number alone often spans an entire province. A bounded street
        # name must resolve to a single compact segment, even inside one city.
        if span>(3.0 if prior_xy else 3.5 if fine else 2.5):continue
        if prior_xy:
            pt=min(allowed,key=lambda p:(km(prior_xy,p),p))
            if km(prior_xy,pt)>(1.2 if prior.get('precision')=='place' else .9):continue
        elif term in anchors:
            pt=min(allowed,key=lambda p:(max(km(q,p) for q in anchors[term]),p))
        else:
            # Medoid of real vertices in this bounded name set. Always road
            # precision with the full evidenced extent, never a house or gate.
            xs=sorted(x for x,y in allowed);ys=sorted(y for x,y in allowed)
            median=(xs[len(xs)//2],ys[len(ys)//2])
            pt=min(allowed,key=lambda p:(km(median,p),p))
        ref,gid,attr,label=matching[pt]
        if attr=='ref' and not (crossings or prior_xy) and (
                span>(1.8 if fine and len(shapes)>=3 else 1) or len(shapes)<2):continue
        if cc=='MY' and hints and not post and not prior and min(km(pt,c) for c,_ in hints)>12:continue
        if cc=='VN' and not shapes and not prior and min(km(pt,c) for c,_ in hints)>12:continue
        ranked.append((len(term),term,pt,ref,gid,attr,label,span,evidence))
    if not ranked:return None
    _,term,pt,ref,gid,attr,label,span,evidence=max(ranked)
    if any(km(pt,x[2])>.4 for x in ranked):return None
    return dict(lon=pt[0],lat=pt[1],source='OpenStreetMap · Geofabrik',source_id=ref,road_id=gid,
                crs='WGS84',precision='street',verified=False,matched=term,road_name=label or term,
                alias=attr,evidence=evidence,span_m=round(span*1000))

