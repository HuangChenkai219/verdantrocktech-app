"""Conservative offline address matching against attributed OSM address and road features."""
from hashlib import sha256
import json
import math
import re
import zipfile

from dev_map_index import normalize
from dev_map_context import (abbreviations, china_areas, china_terms, complete_name, enterprise_site, full_road, my_context,
                             partial_compound, supplementary, _within)

# Extents are rejection gates for homonyms, never coordinates returned by a match.
EXTENTS={
 '珠海市':(113.04,21.79,114.0,22.45),'深圳市':(113.74,22.39,114.64,22.89),
 '广州市':(112.94,22.52,114.07,23.96),'佛山市':(112.36,22.62,113.42,23.61),
 '中山市':(113.12,22.18,113.70,22.79),'阳江市':(111.23,21.43,112.42,22.73),
 '湛江市':(109.49,20.14,110.99,21.99),'云浮市':(111.05,22.34,112.67,23.35),
 'CN':(109.4,20.1,117.34,25.55),'MY':(99.5,.8,119.6,7.55),
 'SG':(103.55,1.15,104.1,1.49),'VN':(102.0,8.14,109.7,23.45),
}
ADDRESS_TYPES={'注册地址':'registered','办公地址':'office','经营地址':'business','生产地址':'production_address',
               '工厂地址':'production_address'}


def address_key(row):
    parts=[row[k] for k in ('country','id','name','addressLabel','address')]
    parts.extend(sorted(set(row.get('sites') or [])))
    return sha256(json.dumps(parts,ensure_ascii=False).encode()).hexdigest()


def inside(box,x,y):
    return box[0]<=x<=box[2] and box[1]<=y<=box[3]


def km(a,b):
    return 111.2*math.hypot((a[0]-b[0])*math.cos(math.radians(a[1])),a[1]-b[1])


def terms(country,address):
    text=normalize(address)
    if country=='CN':
        # Test complete, delimited road and village names, not arbitrary substrings in a longer street.
        for phrase in re.findall(r'[\u3400-\u9fff0-9]+',text):
            for start in [0]+[m.end() for m in re.finditer(r'省|市|县|区|镇|乡|街道|村委会|社区|村|大道|路|街(?!道)|新区|工业园',phrase)]:
                tail=phrase[start:]
                for m in re.finditer(r'大道|公路|路|街(?!道)|巷|村|工业区|工业园区?|科技园|产业园|开发区|工业基地',tail[:22]):
                    val=tail[:m.end()]
                    if len(val)>=3 and not val.isdigit() and val not in ('工业区','工业园','开发区','科技园','产业园'):
                        yield val
    else:
        tokens=text.split()
        for i in range(len(tokens)):
            for n in range(1,min(8,len(tokens)-i)+1):
                value=' '.join(tokens[i:i+n])
                if len(value)<4 or value.isdigit():continue
                if country=='SG' and n==1:continue
                if value not in ('cong nghiep','khu cong nghiep','industrial park','kawasan perindustrian','jalan','duong','taman','industrial estate'):
                    yield value


def local_refs(db,country,root=None):
    refs={}
    for name,x,y in db.execute("SELECT label,x,y FROM geometry WHERE cc=? AND kind='label' AND priority<=5",(country,)):
        key=normalize(name)
        if len(key)>=2:refs.setdefault(key,[]).append((x,y))
    # Map labels favour Chinese spellings. Keep the original and alternative municipal
    # names for rejecting homonyms in local-language addresses, never as candidate sites.
    if root is not None and country in ('MY','VN'):
        path=root/f'names_{country}.zip'
        if path.is_file():
            with zipfile.ZipFile(path) as archive,archive.open(country+'.txt') as stream:
                for line in stream:
                    row=line.decode('utf8').split('\t')
                    if len(row)<19 or row[8]!=country or row[7] not in (
                            'PPLC','PPLA','PPLA2','PPLA3','PPLA4','PPL','PPLX','ADM2'):continue
                    pt=float(row[5]),float(row[4])
                    if row[7]=='ADM2':
                        refs.setdefault('district:'+normalize(row[1]),[]).append(pt)
                        continue
                    major=row[7] in ('PPLC','PPLA') or int(row[14] or 0)>=30000
                    for alias in [row[1],row[2],*row[3].split(',')]:
                        key=normalize(alias)
                        if len(key)<4 or len(key)>55:continue
                        if major:
                            cities=refs.setdefault('city:'+key,[])
                            if pt not in cities:cities.append(pt)
                        points=refs.setdefault(key,[])
                        if not any(km(pt,p)<3 for p in points):points.append(pt)
    return refs


def locality(country,address,refs):
    """Municipal coordinates may reject distant matches, never stand in for an enterprise."""
    if country=='SG':return []
    limits=[]
    if country=='CN':
        labels=[s for s in re.split('(?<=[省市区县镇乡])',address) if s.endswith(('区','镇','县','街道'))]
        for label in labels:
            points=refs.get(normalize(label),[])
            if len(points)==1:limits.append((points[0],20 if label.endswith('镇') else 55))
    else:
        for part in re.split(r'[,;\n]',address)[-5:]:
            raw=normalize(part)
            if not raw or raw.startswith(('tinh ','duong ','pho ','jalan ','lo ','khu ','so ')):continue
            if country=='VN' and raw.startswith(('quan ','huyen ','thi xa ')):
                areas=refs.get('district:'+raw,[])
                if len(areas)==1:limits.append((areas[0],15 if raw.startswith('quan ') else 34))
                continue
            name=re.sub(r'^(?:\d{5}\s+|tp |thanh pho |huyen |quan |thi xa |phuong |xa )','',raw)
            name=re.sub(r' \d{5}$','',name)
            if country=='VN':
                name={'hcm':'ho chi minh','tphcm':'ho chi minh','ho chi minh city':'ho chi minh'}.get(name,name)
            if len(name)<4:continue
            points=refs.get('city:'+name) or refs.get(name,[])
            if len(points)==1:
                limits.append((points[0],28 if country=='MY' or raw.startswith(('phuong ','xa ','quan ')) else 45))
    return limits


def match_address(db,country,address,city='',*,refs=None,name='',areas=None):
    if not address or country not in ('CN','MY','SG','VN'):
        return None
    text=abbreviations(address) if country=='MY' and areas else normalize(address)
    text=re.sub(r'\bjln\b','jalan',text)
    if country=='VN':text=re.sub(r'\bthanh pho\b','tp',text)
    tokens=set(terms(country,text))
    if country=='VN':
        for part in re.split('[,;]',address)[:2]:
            numbered=re.fullmatch(r'(?:so )?\d+[a-z]? (.{5,40})',normalize(part))
            if numbered and not numbered[1].startswith(('duong ','pho ')):
                tokens.add('duong '+numbered[1])
    postal=set(re.findall(r'(?<!\d)\d{6}(?!\d)',address)) if country=='SG' else set()
    business=normalize(name)
    if business:tokens.add(business)
    tokens.update(postal)
    if not tokens or len(tokens)>1200:return None
    district=locality(country,address,refs or {})
    box=EXTENTS.get(city,EXTENTS[country])
    shapes,postal_area=[],[]
    fine=False
    if areas and country=='CN':
        shapes,fine=china_areas(areas,city,address)
        tokens.update(china_terms(text))
    elif areas and country=='MY':
        shapes,hints,ends,postal_area,parts=my_context(db,areas,address,refs or {})
        if hints:
            # Select the postal town over state-name homonyms. Additional
            # consistent towns may describe a long through road.
            if len(set(district))>1 and not postal_area and all(km(pt,hints[0][0])<28 for pt,_ in district):
                district=list(dict.fromkeys(district))
            else:district=hints
    def allowed(x,y):
        if not inside(box,x,y) or not _within(shapes,x,y):return False
        if any(km((x,y),pt)>limit for pt,limit in district):return False
        if postal_area and not any(km((x,y),pt)<4 for pt in postal_area):return False
        return True
    nearby=bool(district or postal_area)
    def independent(term):
        # A village cannot disambiguate itself. Use an independent postal area
        # or a different administrative name when matching Malaysian localities.
        if country!='MY' or not areas:return True
        if postal_area:return True
        known=(refs or {}).get(term,[])
        return any(all(km(pt,value)>.2 for value in known) for pt,_ in district)
    candidates={}
    for term,kind,number,postcode,ref,x,y,caption in db.execute("""
        SELECT t.term,t.kind,t.house,t.postcode,g.ref,g.x,g.y,g.label
        FROM terms t JOIN geometry g ON g.id=t.feature
        WHERE t.cc=? AND t.term IN (SELECT value FROM json_each(?))""",
        (country,json.dumps(sorted(tokens)))):
        if not allowed(x,y):continue
        if kind=='postcode':
            if term not in postal:continue
            rank=90
        elif kind=='address':
            house=normalize(number)
            if not house or not re.fullmatch(r'\d{1,5}[a-z]?',house):continue
            if re.search(r'[\dA-Za-z]\s*[/–—-]+\s*'+re.escape(house)+r'\b',address,re.I):continue
            if country=='CN':
                if term+house+'号' not in text:continue
            else:
                prefix=r'(?:duong |pho )?' if country=='VN' else ''
                road=term.removeprefix('duong ') if country=='VN' else term
                if not re.search(r'(^| )'+re.escape(house)+' '+prefix+re.escape(road)+r'( |$)',text):continue
                if re.search(r'\b(?:lo|ngo|hem|lot|unit|suite|block|tang) '+re.escape(house)+r'\b',text):continue
            if country=='MY' and areas and (not full_road(term,parts,ends) or partial_compound(term,address)):continue
            if country not in ('CN','SG') and not nearby and not (postcode and postcode in text):
                continue
            rank=100
        elif kind=='poi':
            if term in ('industrial area','taman perindustrian','kawasan industri','khu cong nghiep','industrial zone'):continue
            if term==business:
                # A legal name alone does not prove which establishment an address describes.
                if term not in text:continue
            if len(term)<(4 if country=='CN' else 9):continue
            if country not in ('CN','SG') and not nearby:continue
            rank=80
        elif kind=='street':
            if country=='CN':
                if not city or not re.search(r'路|大道|街|巷',term):continue
            elif country=='SG':
                if not re.match(r'^(?:\d+[a-z]? )?'+re.escape(term)+r'( |$)',text):continue
                if re.search(r' (?:north|south|east|west|avenue|street|road|drive|lane) \d+$',text) and not text.endswith(term):continue
            elif country=='MY':
                if not nearby:continue
                if areas:
                    if not full_road(term,parts,ends) or partial_compound(term,address):continue
                elif not re.search(r'^((?:jalan|lorong|persiaran|lebuh|lebuhraya) [a-z]|.+ road$)',term) or not any(
                        re.sub(r' \d{5}$','',re.sub(r'\bjln\b','jalan',normalize(s))).endswith(term)
                        for s in re.split(r'[,;\n]',address)):continue
            elif country=='VN':
                if len(term)<7 or not district:continue
                if not (term.startswith('duong ') or 'duong '+term in text or 'pho '+term in text
                        or term.startswith('pho ') and term in text):continue
            rank=60
        elif kind=='locality':
            if country=='CN':
                if not city or not term.endswith(('村','社区')):continue
            elif country=='VN':
                if not district or not any(prefix+term+' ' in text+' ' for prefix in ('thon ','ap ','ban ','khu pho ')):continue
            elif country=='MY':
                if not nearby or not independent(term) or not term.startswith(('taman ','kampung ','kawasan ')):continue
                if areas and not complete_name(term,parts,ends):continue
            else:continue
            rank=45
        else:continue
        if country!='CN' and kind in ('street','locality') and re.search(
                r'\b'+re.escape(term)+r' (?!\d{5}\b)\d',text) and not re.search(
                r'\b'+re.escape(term)+r'\s+#',address.casefold()):
            # Avoid matching a parent road to a numbered side road. A unit following
            # the Singapore # separator is not part of the road name.
            if country!='SG':continue
        candidates.setdefault((rank,len(term),term),[]).append((x,y,ref))
    if areas:
        site=enterprise_site(areas,country,business,text,shapes,fine)
        if site and allowed(*site[:2]):
            evidence='企业全名与所属镇街相符' if country=='CN' else '企业全名与道路相符'
            candidates[(85,len(evidence),evidence)]=[site]
    if areas and (country=='CN' and city or country=='MY' and nearby):
        for term,kind,ref,x,y,road,number,code in supplementary(areas,country,text,tokens,fine=fine):
            if not allowed(x,y):continue
            if not independent(term):continue
            if country=='MY' and kind=='settlement' and not complete_name(term,parts,ends):continue
            if term in ('industrial area','taman perindustrian','kawasan industri','industrial zone',
                        'industrial estate','kampung baru','kawasan perindustrian','kawasan perusahaan'):continue
            if road and road not in text:continue
            if number and road and not (number+' '+road in text or road+number+'号' in text):continue
            if country=='MY' and re.search(r'\b'+re.escape(term)+r' (?!\d{5}\b)\d',text):continue
            rank=45 if kind=='settlement' else 80
            # One way can appear in both indexes. Its representative point is
            # inside the polygon even when the vertex mean lies outside.
            key=(rank,len(term),term)
            candidates[key]=[p for p in candidates.get(key,()) if p[2]!=ref]+[(x,y,ref)]
    while candidates:
        choice=max(candidates)
        rank,size,term=choice
        values=candidates[choice]
        x1=min(p[0] for p in values);x2=max(p[0] for p in values)
        y1=min(p[1] for p in values);y2=max(p[1] for p in values)
        span=km((x1,y1),(x2,y2))
        if span<=(.075 if rank>=90 else .6 if rank>=80 else 5 if rank==60 else .8):break
        if not areas or rank!=60:return None
        # Long roads are unsuitable as single markers. Try only a separately
        # named village/community, never a shorter prefix of the same street.
        candidates={k:v for k,v in candidates.items() if k[0]<60}
    else:return None
    if any(k[:2]==(rank,size) and k!=choice and km(v[0],values[0])>.4 for k,v in candidates.items()):
        return None
    mid=((x1+x2)/2,(y1+y2)/2)
    # Pick a vertex on the actual matched geometry, not a centre between streets.
    x,y,ref=min(values,key=lambda item:(item[2].startswith('g'),km(item,mid),item[2]))
    precision={100:'address',90:'postal',85:'company_place',80:'place',60:'street',45:'locality'}[rank]
    source='GeoNames · CC BY 4.0' if ref.startswith('g') else 'OpenStreetMap · Geofabrik'
    return dict(lon=x,lat=y,crs='WGS84',source=source,source_id=ref,
                precision=precision,verified=False,matched=term,span_m=round(span*1000))


def recover_destination(db,cc,address,places,refs):
    """Use existing, concordant labels for misses only. Never replace a prior match.

    A building and its address must be tagged on the same object. A street
    number on its own, slash suffix, short prefix or district is not enough.
    """
    if cc not in ('SG','VN') or places is None:return None
    if cc=='SG':
        pair=re.fullmatch(r'\s*\d+[A-Za-z]?\s*/\s*\d+[A-Za-z]?\s+([^#]+)(?:#.*)?',address)
        if pair:
            street=normalize(pair[1])
            hit=match_address(db,cc,street)
            if hit and hit['precision']=='street' and hit['matched']==street:return hit
    text=normalize(address)
    names=set(terms(cc,text))
    if len(names)>1200:return None
    hits=[]
    for label,road,number,ref,x,y in places.db.execute("""
        SELECT name,road,number,ref,x,y FROM places
        WHERE name IN (SELECT value FROM json_each(?)) AND kind IN ('building','industry')
        AND road!='' AND number!=''""",(json.dumps(sorted(names)),)):
        if not inside(EXTENTS[cc],x,y) or len(label)<8 or len(road)<6:continue
        if not re.fullmatch(r'\d{1,5}[a-z]?',number):continue
        if re.search(r'[\da-z]\s*[/–—-]+\s*'+re.escape(number)+r'\b',address,re.I):continue
        street=road.removeprefix('duong ') if cc=='VN' else road
        if not re.search(r'\b'+re.escape(number)+r' (?:duong )?'+re.escape(street)+r'\b',text):continue
        if re.search(r'\b(?:lot|unit|suite|lo|ngo|hem|block|tang) '+re.escape(number)+r'\b',text):continue
        if re.search(r'\b'+re.escape(label)+r' (?:annex[e]?|[ivx]+|\d+)\b',text):continue
        if cc=='SG' and not text.startswith(number+' '+road+' '):continue
        if cc=='VN' and not label.startswith(('toa nha ','cao oc ')):continue
        districts=locality(cc,address,refs)
        if any(km((x,y),pt)>limit for pt,limit in districts):continue
        hits.append((label,road,ref,x,y))
    if len({p[2] for p in hits})!=1:return None
    label,road,ref,x,y=max(hits)
    return dict(lon=x,lat=y,crs='WGS84',source='OpenStreetMap · Geofabrik',source_id=ref,
                precision='address',verified=False,matched=label+' · '+road,span_m=0)
