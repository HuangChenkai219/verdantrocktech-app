"""Market-specific constraints for local geocoding. Administrative areas can veto
a result or disambiguate a named feature. They never become a marker themselves.
"""
import json
import re

import shapely

from dev_map_index import normalize


def abbreviations(value):
    text=normalize(value)
    return re.sub(r'\b(?:jln|lrg|kg|kpg|tmn|sg|bdr|kwsn)\b',lambda m:{
        'jln':'jalan','lrg':'lorong','kg':'kampung','kpg':'kampung','tmn':'taman',
        'sg':'sungai','bdr':'bandar','kwsn':'kawasan'}[m[0]],text)


class Areas:
    """Per-snapshot reader. Its bounded shape cache expires with the SQLite handle."""
    def __init__(self,db):
        self.db=db
        self.areas={}
        self.names={}
        for name,ref,level in db.execute("SELECT name,ref,level FROM aliases JOIN boundary USING(ref)"):
            self.names.setdefault(name,[]).append((ref,level))

    def find(self,names,levels,parents=()):
        found={}
        for name in names:
            for ref,level in self.names.get(name,()):
                if level not in levels:continue
                if ref not in self.areas:
                    raw=self.db.execute('SELECT wkb FROM boundary WHERE ref=?',(ref,)).fetchone()[0]
                    shape=shapely.from_wkb(raw)
                    shapely.prepare(shape)
                    self.areas[ref]=shape
                shape=self.areas[ref]
                if parents and not all(p.covers(shape.representative_point()) for p in parents):
                    continue
                found[ref]=shape
        return next(iter(found.values())) if len(found)==1 else None


def _within(shapes,x,y):
    return all(shapely.intersects_xy(shape,x,y) for shape in shapes)


def china_areas(areas,city,address):
    if not city:return [],False
    parent=areas.find([city],{5})
    shapes=[parent] if parent is not None else []
    place=normalize(address).removeprefix('广东省').removeprefix(city).strip()
    district=re.match(r'^([一-龥]{1,6}?(?:区|县|市))',place)
    if district:
        shape=areas.find([district[1]],{6,7},shapes)
        if shape is not None:
            shapes.append(shape)
            place=place[district.end():].strip()
    town=re.match(r'^([一-龥]{1,7}?(?:街道|镇|乡|街(?=[一-龥])))',place)
    local=False
    if town:
        alias=town[1]+'道' if town[1].endswith('街') else town[1]
        shape=areas.find([alias],{8,9},shapes)
        if shape is not None:
            shapes.append(shape)
            local=True
    return shapes,local


# Administrative names on their own are too broad to place a company.
MY_STATE=re.compile(r'(?:^| )(johor|kedah|kelantan|melaka|malacca|negeri sembilan|pahang|'
                    r'pulau pinang|penang|perak|perlis|sabah|sarawak|selangor|terengganu)'
                    r'(?: darul .+)?$')
MY_STREET=re.compile(r'^(?:jalan|lorong|persiaran|lebuh|lebuhraya|lintang|tingkat|medan|solok|laluan|lengkok|susur) [a-z0-9]|.+ road$')
MY_SUFFIX=re.compile(r'^(?:taman|kawasan|mukim|bandar|pusat|kampung|sek(?:syen)?|section|sect|'
                     r'industrial|wisma|menara|off|no|blok|block|lot|batu|p o box|ku\d|ks\d)\b')


def my_context(db,areas,address,refs):
    """Find a postal town even in 'Jalan ... 12345 Town, State' and merged lines."""
    parts=[abbreviations(re.sub(r'\s*\(s\.?c\.?\)\s*$','',p,flags=re.I)).removesuffix(' malaysia')
           for p in re.split(r'[,;\n]',address)]
    parts=[p for p in parts if p and p!='malaysia']
    shapes=[]
    hints=[]
    ends=set()
    postal=[]
    for part in reversed(parts[-4:]):
        state=MY_STATE.search(part)
        if state and state.start()>0:
            # Jalan Melaka in Kuala Lumpur is a street, not a state hint.
            # Similarly "Kuala Terengganu" is an undivided town name.
            prefix=part[:state.start()].strip()
            known_town=any('city:'+' '.join(prefix.split()[-n:]) in refs for n in range(1,5))
            if (not known_town or 'city:'+re.sub(r'^\d{5} ','',part) in refs):
                state=None
        if state:
            geom=areas.find([state[1]],{4})
            if geom is not None and not shapes:shapes.append(geom)
            part=part[:state.start()].strip()
        code=re.search(r'(?:^| )(\d{5})(?: |$)',part)
        if code and not re.search(r'\b(?:lot|pt|no|ptd|box) \d{5}',part):
            if not postal:
                points=db.execute("""SELECT DISTINCT g.x,g.y FROM terms t
                    JOIN geometry g ON g.id=t.feature
                    WHERE t.cc='MY' AND t.kind='postcode' AND t.term=? LIMIT 1000""",(code[1],)).fetchall()
                if len(points)>=3 and max(x for x,y in points)-min(x for x,y in points)<.26 and (
                        max(y for x,y in points)-min(y for x,y in points)<.26):
                    postal=points
            part=part[code.end():].strip() or part[:code.start()].strip()
        if not part:continue
        words=part.split()
        for n in range(min(5,len(words)),0,-1):
            term=' '.join(words[-n:])
            if len(term)<4 or not re.fullmatch('[a-z ]+',term):continue
            if term in {'jalan','bandar','taman','malaysia','industrial area','kawasan perindustrian',
                        'kampung baru','selatan','utara','barat','timur','tengah','baru','indah'}:
                continue
            if MY_STREET.match(term) or MY_STATE.search(term):continue
            prefix=' '.join(words[:-n])
            if prefix.split() and prefix.split()[-1] in ('jalan','lorong','persiaran','lebuh','lebuhraya'):continue
            pts=refs.get('city:'+term) or refs.get(term,[])
            if not pts:continue
            pts=[p for p in pts if _within(shapes,*p)]
            if len(pts)!=1:continue
            # Do not extract a town from a road name or unqualified building suffix.
            if prefix and len(term)<5 and 'city:'+term not in refs:continue
            ends.add(term)
            if not hints:
                hints.append((pts[0],22 if 'city:'+term in refs else 14))
            break
        if hints and postal:break
    return shapes,hints,ends,postal,parts


def partial_compound(term,address):
    """A hyphen joins the names on a through road. Never accept just its first leg."""
    for part in re.split(r'[,;\n]',address):
        for m in re.finditer(r'\s*[-–—]\s*(?=[a-zA-Z])',part):
            if (' '+abbreviations(part[:m.start()])).endswith(' '+term):return True
    return False


def complete_name(term,parts,ends):
    for part in parts:
        m=re.search(r'(?:^| )'+re.escape(term)+r'(?= |$)',part)
        if not m:continue
        tail=part[m.end():].strip()
        if not tail or tail in ends or MY_SUFFIX.match(tail) or re.match(r'^\d{5}\b',tail):
            return True
        if MY_STREET.match(tail) or any(tail.startswith(place+' ') and MY_STATE.fullmatch(
                tail[len(place)+1:]) for place in ends):return True
    return False


def full_road(term,parts,ends):
    return bool(MY_STREET.search(term)) and complete_name(term,parts,ends)


def enterprise_site(areas,country,business,text,shapes,fine):
    """A corporate POI needs the complete legal name plus independent location evidence."""
    if country=='CN':
        if not fine or len(shapes)<2 or not business.endswith('有限公司'):return None
    elif country=='MY':
        if not business.endswith((' sdn bhd',' berhad')):return None
    else:return None
    sites=areas.db.execute("""SELECT ref,x,y,road,number FROM places
        WHERE name=? AND kind='industry' LIMIT 2""",(business,)).fetchall()
    if len(sites)!=1:return None
    ref,x,y,street,number=sites[0]
    if country=='MY' and (not street or not re.search(r'\b'+re.escape(street)+r'\b',text)):return None
    if street and street not in text:return None
    if number and (not street or number+' '+street not in text and street+number+'号' not in text):return None
    return x,y,ref


def china_terms(text):
    # Require a name boundary: a suffix of a longer village name is not evidence.
    for phrase in re.findall(r'[一-龥0-9]+',text):
        for offset in [0]+[m.end() for m in re.finditer(r'省|市|县|区|镇|乡|街道|村委会|社区|村|路|街(?!道)',phrase)]:
            tail=phrase[offset:]
            for m in re.finditer(r'社区|工业园区?|工业区|产业园|大厦|广场|商务中心|科技园|村',tail[:16]):
                if m.start()>=2 or m.start()==1 and m[0]=='村':
                    yield tail[:m.end()]


def supplementary(areas,country,text,tokens,*,fine):
    """Yield only bounded, explicitly named features. No city, district or town centroids."""
    terms=set(tokens)
    short={}
    if country=='CN':
        terms.update(china_terms(text))
        # Many villages omit 村 in the gazetteer. A short form needs a confirmed
        # enclosing township, not just a municipal bounding box.
        if fine:
            for term in sorted(terms):
                if term.endswith('村') and 3<=len(term)<=9:short[term[:-1]]=term
    if not terms or len(terms)>1200:return
    for label,kind,ref,x,y,road,number,postcode in areas.db.execute("""
        SELECT name,kind,ref,x,y,road,number,postcode FROM places
        WHERE name IN (SELECT value FROM json_each(?)) AND kind!='anchor'""",
        (json.dumps(sorted(terms|set(short))),)):
        term=short.get(label,label)
        if kind=='settlement':
            if country=='CN':
                if not term.endswith(('村','社区')):continue
            elif not term.startswith(('taman ','kampung ','kawasan ','bandar ')):continue
        elif country=='CN':
            if len(term)<4 or not term.endswith(('工业区','工业园','科技园','工业园区','产业园','大厦','广场','商务中心')):continue
        elif len(term)<9:continue
        if not re.search(re.escape(term) if country=='CN' else r'\b'+re.escape(term)+r'\b',text):continue
        yield term,kind,ref,x,y,road,number,postcode
