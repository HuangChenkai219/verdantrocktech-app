"""Singapore evidence matching. No I/O, external identifiers or candidate promotion."""
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime
from html.parser import HTMLParser
import json
import re

from ..enrichment.contacts import normalize_phone, parse_email
from . import sg_bca_bulk as bulk
from .sg_bca import directory_result, DirectoryProjectionError
from .cross_source import _name_parts
from .sg_bca_leads import enterprise_id, observation_id

SITES = {'sci':'https://scinst.org.sg/precaster-accreditation-scheme/',
         'cncas':'https://www.cncas.org.sg/members/'}
TERMS = ('precast','concrete','cement','pile','grinding','slag','ggbs','cementitious')
QUERIES = ('tail', *TERMS)
SIZE = 100


def age(expiry, today):
    return 'unknown' if expiry is None else 'expired' if expiry < today else 'current'


def query_key(field, value, offset=0, limit=SIZE):
    if (type(offset) is not int or type(limit) is not int or offset<0 or offset+limit>1000
            or not 1<=limit<=SIZE or not isinstance(value,str)):
        raise ValueError('bca_response_scope')
    if field=='keyword':
        if (not re.fullmatch(r'[a-z]{2,32}(?:[ -][a-z]{2,32}){0,3}',value)
                or set(re.split('[ -]',value)) & {'ltd','pte','limited','singapore','llp','inc','private'}):
            raise ValueError('bca_response_scope')
        if value in TERMS and offset==0 and limit==SIZE:
            return value
    elif field=='workhead' and re.fullmatch(r'[A-Z]{2}[0-9]{2}[A-Z]?|SB\(PC\)',value):
        if (value,offset,limit)==('CR10B',50,SIZE):
            return 'tail'
    else:
        raise ValueError('bca_response_scope')
    return f'{field}:{value}:{offset}:{limit}'


def parts(key):
    if key.startswith('recheck-') and key[8:] in TERMS[:4]:
        return 'keyword',key[8:],0,SIZE
    if key=='tail':
        return 'workhead','CR10B',50,SIZE
    if key in TERMS:
        return 'keyword',key,0,SIZE
    field,value,offset,limit=key.split(':')
    if query_key(field,value,int(offset),int(limit))!=key:
        raise ValueError('bca_response_scope')
    return field,value,int(offset),int(limit)


def plan(key):
    field,value,offset,limit=parts(key)
    request = bulk.request_plan()
    params = request['parameters']
    params.update(offset=offset, limit=limit, sort='_id asc')
    if field=='keyword':
        del params['filters']
        params['q'] = json.dumps({'company_name':value},separators=(',',':'))
    else:
        params['filters']=json.dumps({'workhead':value},separators=(',',':'))
    request['maximum_records'] = limit
    return request


def parse(raw, key):
    field,value,offset,limit=parts(key)
    result = directory_result(raw,offset=offset,maximum=limit)
    if result.get('limit',limit)!=limit:
        raise ValueError('bca_response_scope')
    records = result['records']
    more = result.get('total',0)>offset+len(records) or len(records)==limit and 'total' not in result
    if field=='workhead':
        if not records and not result['fields']:
            return bulk.Sample((),False,bulk._filter_shape(result.get('filters'),value))
        sample = bulk.project(result,workhead=value,maximum=limit)
        return replace(sample,possibly_truncated=more)
    # Keyword queries can return nine anonymous descriptors and two named
    # search metadata descriptors. Inspect names only; never index extra values.
    projected = []
    allowed=set(bulk.FIELDS)
    descriptors=result['fields']
    named=[d['id'] for d in descriptors if isinstance(d.get('id'),str)]
    extras=set(named)-allowed-{'_id'}
    named_business=set(named)&allowed
    if records and (len(named)!=len(set(named)) or len(extras)>2 or
            (named_business!=allowed and not (not named_business and sum(not d for d in descriptors)==len(allowed)))
            or any(d and not isinstance(d.get('id'),str) for d in descriptors)
            or extras & {'additional_info','grade'}):
        raise DirectoryProjectionError('bca_descriptor_scope',descriptors,records)
    for index,row in enumerate(records):
        if not allowed<=row.keys() or row.keys()-allowed-{'_id'}-extras:
            err=DirectoryProjectionError('bca_row_scope',result['fields'],records,row=row,row_index=index)
            err.structure['missing_count']=len(allowed-row.keys())
            err.structure['unexpected_count']=len(row.keys()-allowed-{'_id'}-extras)
            raise err
        head = row['workhead']
        if (not isinstance(head,str) or not re.fullmatch(r'[A-Z0-9()/-]{2,16}',head)
                or not isinstance(row['company_name'],str) or value not in row['company_name'].casefold()):
            raise ValueError('bca_response_scope')
        projected.append(bulk._observation({k:row[k] for k in bulk.FIELDS},head))
    return bulk.Sample(tuple(projected),more,'keyword')


@dataclass(frozen=True,repr=False)
class DirectoryFact:
    kind: str
    name: str
    phones: tuple[str,...]
    expiry: date | None = None
    email: str | None = None
    postal: str | None = None


class _Directory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines, self.rows, self.current, self.cell, self.line = [],[],[],[],[]
        self.hidden = 0

    def flush(self):
        line=' '.join(''.join(self.line).split())
        if line:
            self.lines.append(line)
        self.line=[]

    def handle_starttag(self,tag,attrs):
        if tag in {'script','style','noscript'}:
            self.hidden+=1
        if tag in {'br','p','div','h2','h3','h4','h5','strong','li'}:
            self.flush()
        if tag=='tr':
            self.current=[]
        if tag in ('td','th'):
            self.cell=[]

    def handle_endtag(self,tag):
        if tag in {'script','style','noscript'}:
            self.hidden=max(0,self.hidden-1)
        if tag in {'p','div','h2','h3','h4','h5','strong','li'}:
            self.flush()
        if tag in ('td','th'):
            self.current.append(' '.join(' '.join(self.cell).split()))
        if tag=='tr' and self.current:
            self.rows.append(self.current)
            self.current=[]

    def handle_data(self,data):
        if not self.hidden:
            self.line.append(data)
            self.cell.append(data)


def _phones(text):
    if re.search(r'\b(private|personal|fax|mobile of)\b',text,re.I):
        return ()
    values = re.findall(r'(?<!\d)(?:(?:\+?65|\(65\))[\s.-]*)?[3689]\d{3}[\s.-]*\d{4}(?!\d)',text)
    return tuple(sorted({p for raw in values if (p:=normalize_phone(raw.replace('(65)','+65'),'SG'))}))


def parse_directory(kind, html):
    if kind not in SITES or len(html)>1048576:
        raise ValueError('directory_scope')
    doc=_Directory()
    doc.feed(html)
    doc.close()
    doc.flush()
    result=[]
    if kind=='cncas':
        name=postal=None
        for line in doc.lines:
            if re.fullmatch(r'.{2,140}\b(?:LTD|LIMITED)\.?',line,re.I):
                name,postal=line,None
            elif name and (m:=re.search(r'\bSingapore\s*(\d{6})\b',line,re.I)):
                postal=m[1]
            elif name and re.match(r'^Tel(?:ephone)?\s*:',line,re.I) and (phones:=_phones(line)):
                result.append(DirectoryFact(kind,name,phones,postal=postal))
            elif name and result and result[-1].name==name and re.match(r'^E-?mail\s*:',line,re.I):
                value=parse_email(line.partition(':')[2].strip())
                if value.normalized and value.business_prefix:
                    result[-1]=replace(result[-1],email=value.normalized)
    else:
        for row in doc.rows:
            if not any(re.search(r'\bPC[1-4]\b',c,re.I) for c in row):
                continue
            company=next((c for c in row if re.search(r'\b(?:LTD|LIMITED)\.?$',c,re.I)),None)
            dates=[]
            for cell in row:
                for fmt in ('%d-%b-%y','%d-%b-%Y','%d/%m/%Y'):
                    try:
                        dates.append(datetime.strptime(cell,fmt).date())
                        break
                    except ValueError:
                        continue
            if company and len(dates)==2 and dates[1]>=dates[0]:
                phones=tuple(sorted({p for c in row if '@' not in c for p in _phones(c)}))
                result.append(DirectoryFact(kind,company,phones,dates[1]))
    if len(result)>100:
        raise ValueError('directory_limit')
    return result


def canonical(name):
    return _name_parts(name,'SG')[0]


def add_registration(base, fresh):
    """Keep the original enterprise and all its facts. Only add the verified workhead."""
    from .contracts import fingerprint
    if (not base or base.uen != fresh.uen or base.enterprise_id != fresh.enterprise_id
            or base.enterprise_id != enterprise_id(base.uen) or base.synthetic != fresh.synthetic
            or canonical(base.name)!=canonical(fresh.name) or base.identity_conflict
            or fresh.identity_conflict or len(base.qualification_fields)>=30):
        return None
    fields = [f for f in fresh.qualification_fields if f.field=='company_type' and
              f.source_provider=='sg_bca' and f.fact.source_field=='workhead']
    if len(fields)!=1:
        return None
    extra=fields[0]
    if any(f.evidence_id==extra.evidence_id or (f.field==extra.field and f.fact.value==extra.fact.value)
           for f in base.qualification_fields):
        return None
    return base.model_copy(update=dict(qualification_fields=[*base.qualification_fields,extra],
        source_revision=fingerprint(dict(original=base.source_revision,supplement=extra.revision))))


def correlate(facts, registrations):
    """A unique registered name may supply a missing phone. Keep explicit conflicts separate."""
    names=defaultdict(set)
    phones=defaultdict(set)
    for row in registrations:
        key=observation_id(row)
        names[canonical(row.name)].add(key)
        phones[key].update(row.phones)
    matched=defaultdict(list)
    for fact in facts:
        possible=names[canonical(fact.name)]
        if len(possible)==1:
            key=next(iter(possible))
            if fact.phones and (not phones[key] or phones[key].intersection(fact.phones)):
                matched[key].append(fact)
    return dict(matched)


def osm_links(objects, registrations):
    from .osm_coverage import parsed_contacts
    known={enterprise_id(r.uen) for r in registrations if r.uen}
    linked=defaultdict(list)
    for obj in objects:
        tags=obj['tags']
        refs={tags[k].strip().upper() for k in ('ref:UEN','ref:uen') if tags.get(k)}
        if len(refs)==1:
            key=enterprise_id(next(iter(refs)))
            if key in known:
                linked[key].append(obj)
        elif not refs:
            name=tags.get('operator') or tags.get('name') or tags.get('name:en')
            phones=tuple(v['normalized'] for v in parsed_contacts(tags)
                         if v['kind']=='phone' and not v['private'] and v['normalized'])
            if name and phones:
                for key in correlate([DirectoryFact('osm',name,phones)],registrations):
                    linked[key].append(obj)
    return dict(linked)
