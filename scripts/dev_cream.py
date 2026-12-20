"""Approved public MY certification and corporate contact pages. No site crawling."""
from html.parser import HTMLParser
import re
import json
import hashlib
import os
from datetime import datetime, timedelta
from uuid import uuid4
import d4_workspaces as workspaces
from dev_myhijau import Directory, KIND
from dev_cidb import read_available, combine, renewal_due
from verdantrock_leads.lead_collection.myhijau import phone, Text
from verdantrock_leads.lead_collection.target_markets import segments
from verdantrock_leads.enrichment.contacts import parse_email

import dev_my_coverage_review as review
from dev_cidb import Certification
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.lead_collection.myhijau import product_type
from verdantrock_leads.lead_collection.contracts import stable_id
from verdantrock_leads.cleaning import normalize_name, normalize_match_text

# Corporate links independently established in MY-LEAD-SOURCE-01.
URLS = {
    'geo_work':'https://geosepakat.com.my/services/',
    'geo':'https://geosepakat.com.my/contact/',
    'structural_work':'https://structuralworks.com.my/engineering-solutions/',
    'structural':'https://structuralworks.com.my/contact/',
    'kl_work':'https://www.klgeotechnics.com/services.html',
    'kl':'https://www.klgeotechnics.com/contact.html',
    'gdb':'https://www.gdbgsb.com.my/about-us',
    'gdb_contact':'https://www.gdbgsb.com.my/contact-us',
    'cepco':'https://cepco.com.my/',
    'cepco_contact':'https://cepco.com.my/contact-us.php',
    'lmpg':'https://www.lmpg.com.my/',
    'ame':'https://ameconstruction.com.my/contact-us-2/',
    'amcan':'https://amcan.com.my/contact-us/',
    'mastrak':'https://mastrak.my/contact/',
    'terapan':'https://terapangroup.com/about-us/',
    'mgb_contact':'https://mgbgroup.com.my/contact/',
    'starken':'https://starkendrymix.com.my/index.php/about-starken-drymix/',
    'gmix':'https://www.gmixindustries.com/',
    'cmi':'https://cmidrymix.com/',
    'stresscon':'https://www.stresscon.com.my/',
    'cream':'https://www.cream.my/cream-certification-services',
    'suntiga':'https://suntiga.com/contact/',
    'cima':'https://www.cima.com.my/contactus',
    'acotec':'https://www.acotec.com.my/contact-us/',
    'mdc':'https://www.mdc-concrete.com.my/contact/info.html',
    'sabah':'https://sabahcement.com.my/contact/',
    'procast':'https://pro-cast.co/contact-us/',
    'excel':'https://www.excel-precast.com.sg/regional-locations/',
    'mgb':'https://mgbgroup.com.my/manufacturing-division/',
}


def endpoint(name):
    if name not in URLS:
        raise WorkerError('authorization_scope')
    return URLS[name]


class Cream(Certification):
    source = 'cream'
    policy_reader = staticmethod(review.current)
    endpoint = staticmethod(endpoint)

    def __init__(self, owner, connection, verify):
        super().__init__(owner,connection,verify)
        self.cache = owner.directory/'cream-projections'

    def read(self):
        scope, actor = self.authorize()
        with self.management.connect() as db:
            entries = [json.loads(v[0]) for v in db.execute(
                'SELECT value FROM objects WHERE kind=? AND owner=?',(KIND,actor.employee_id))]
        result = {}
        for item in entries:
            ref=item.get('cream_ref')
            if not ref or ref['grant']!=scope['revision'] or datetime.fromisoformat(ref['until'])<=self.worker.clock():
                continue
            key=item['enterprise_id']
            raw=self.load_blob(scope,key,ref['file'])
            if hashlib.sha256(raw).hexdigest()!=ref['sha256']:
                raise WorkerError('source_version_changed')
            fact=json.loads(raw)
            if fact['enterprise_id']!=key:
                raise WorkerError('authorization_scope')
            result[key]=fact
        return result

    def run(self, update):
        with workspaces.file_lock(self.owner.directory/'dev-standing-review.lock'):
            scope,actor=self.authorize()
            update('reading',0)
            self.cleanup()
            run=str(uuid4())
            fetch,attempts=self.fetcher(scope,actor,run,update)
            raw={}
            received={}
            failures=[]
            deadline=datetime.fromisoformat(scope['valid_until'])
            for route in ('cream','suntiga','cima','acotec','sabah','ame','mgb_contact','terapan','gmix','cmi',
                          'stresscon','geo_work','geo','structural_work','structural','kl_work','kl','cepco','cepco_contact'):
                item=self.cached(scope,route,720)
                if not item or renewal_due(item[0],self.worker.clock(),deadline):
                    try:
                        fetch(route)
                    except WorkerError as exc:
                        if exc.code not in ('provider_error','task_timeout','api_http_error','unsafe_resume','request_budget'):
                            raise
                        failures.append(route)
                        if not item:
                            continue
                    item=self.cached(scope,route,720)
                if item:
                    received[route]=item[0]
                    raw[route]=item[1]
            if not received:
                raise WorkerError('provider_error')
            update('matching',len(raw))
            clients=[]
            if 'cream' in raw:
                try:
                    clients=parse_clients(raw['cream'])
                except ValueError:
                    with self.management.connect() as db:
                        ticket=db.execute("SELECT json_extract(value,'$.usage_id') FROM objects WHERE kind='cream_receive' "
                            "AND owner=? AND json_extract(value,'$.body_sha256')=? ORDER BY rowid DESC LIMIT 1",
                            (actor.employee_id,hashlib.sha256(raw['cream']).hexdigest())).fetchone()
                    if ticket:
                        self.reject(scope,actor,run,ticket[0])
                    raise WorkerError('response_format') from None
            websites=[dict(r,_routes=[k]) for k,v in raw.items() if k!='cream' for r in website_rows(k,v)]
            websites.extend(additional_websites(raw,clients))
            mh=read_available(Directory(self.owner,self.connection,self.verify)) or []
            cidb=read_available(Certification(self.owner,self.connection,self.verify)) or []
            prior,_=combine(mh,cidb)
            previous, _=supplement(prior,self.read())
            facts,matched,unmatched=correlate(previous,clients,websites)
            _,counts=supplement(previous,facts)
            with self.management.connect() as db:
                known={r[0]:json.loads(r[1]) for r in db.execute(
                    'SELECT natural_key,value FROM objects WHERE kind=? AND owner=?',(KIND,actor.employee_id))}
            refs={}
            for key, fact in facts.items():
                routes=set(fact.get('website',{}).get('_routes',[]))
                if fact.get('registrations'):
                    routes.add('cream')
                observed=min(received[k] for k in routes)
                until=min(observed+timedelta(days=scope['retention_days']),deadline)
                if until<=self.worker.clock():
                    raise WorkerError('source_rights')
                blob=json.dumps(fact,sort_keys=True).encode()
                digest=hashlib.sha256(blob).hexdigest()
                old=known.get(key,{}).get('cream_ref')
                if old and old['grant']==scope['revision'] and old['until']==until.isoformat() and old['sha256']==digest:
                    continue
                file=self.store_blob(scope,key,blob)
                os.utime(file,(observed.timestamp(),observed.timestamp()))
                refs[key]=dict(file=file.stem,grant=scope['revision'],sha256=digest,until=until.isoformat(),run=run)
            update('admitting',len(facts))
            self.check(scope)
            result=dict(id=run,**counts,requests=len(attempts),entries=len(clients),matched=matched,
                        unmatched=unmatched,websites=len(websites),evidence_writes=len(refs),failures=failures)
            if not refs:
                return result
            def commit(db):
                with self.worker.store.connect() as con:
                    self.worker._emergency_gate(con,self.source)
                if any(self.worker.clock()>=datetime.fromisoformat(ref['until']) for ref in refs.values()):
                    raise WorkerError('source_rights')
                for key, ref in refs.items():
                    prev=db.execute('SELECT * FROM objects WHERE kind=? AND natural_key=?',(KIND,key)).fetchone()
                    if prev:
                        if prev['owner']!=actor.employee_id or json.loads(prev['value'])!=known.get(key):
                            raise WorkerError('authorization_scope')
                        self.management._update(db,self.management._row(prev),dict(known[key],cream_ref=ref))
                    elif facts[key].get('website'):
                        self.management._insert(db,KIND,actor.employee_id,dict(enterprise_id=key,provider=self.source,
                            grant=scope['revision'],country_code='MY',cream_ref=ref),key)
                    else:
                        raise WorkerError('source_rights')
                return result
            return self.command(scope,actor,run,'cream_formal_admit',dict(refs=refs),commit)


class Table(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        if tag in ('th', 'td'):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('td','th') and self.cell is not None:
            self.row.append(' '.join(' '.join(self.cell).split()))
            self.cell = None
        if tag == 'tr' and self.row:
            self.rows.append(self.row)
            self.row = []


def parse_clients(raw):
    table = Table()
    table.feed(raw.decode('utf-8-sig'))
    result = []
    header = False
    for fields in table.rows:
        if any('name of certificate holder' in v.lower() for v in fields):
            header = True
            continue
        if not header or len(fields) != 7 or not fields[0].rstrip('.').isdigit():
            continue
        _, name, number, product, standard, country, status = fields
        if re.search(r'\b(?:13225|14992|13747):', standard) and re.search(
                r'floor plates?|wall elements?|structu?a?l elements?', product,re.I):
            product = 'Precast concrete · '+product
        if country.casefold() != 'malaysia' or not product_type(product):
            continue
        key = normalize_name(normalize_match_text(name))
        if not key or not number:
            continue
        result.append(dict(enterprise_id=stable_id('MY','company',key), name=name, number=number,
                           product=product, status=status))
    if not header:
        raise ValueError('unexpected_certification_table')
    return result


def website_rows(channel,raw):
    """Use explicit company blocks and their own labels. Never walk into another division."""
    text=Text()
    text.feed(raw.decode('utf-8-sig'))
    values=text.parts
    rows=[]
    def add(name, address, tel, email, product, label='企业联系地址'):
        name=' '.join(name.split())
        address=' '.join(address.split())
        tel=phone(re.sub(r'^Tel\s*:\s*','',tel,flags=re.I).split(',')[0])
        mail=parse_email(email).normalized if '@' in email else ''
        if not (name and address and (tel or mail) and product_type(product)):
            return
        rows.append(dict(enterprise_id=stable_id('MY','company',normalize_name(normalize_match_text(name))),
                         country_code='MY',name=name,address=address,address_type=label,phone=tel,email=mail or '',
                         company_type=product_type(product),product=product,source=endpoint(channel),
                         segments=segments(product),expiry=''))
    if channel=='suntiga':
        for i,v in enumerate(values):
            if v.upper()=='HEAD OFFICE' and len(values)>i+6 and values[i+1].lower()=='suntiga concrete sdn bhd':
                block=values[i+3:i+7]
                if 'Kuala Lumpur' in block[1] and not any('sdn bhd' in v.lower() for v in block):
                    add(values[i+1],' '.join(block[:2]),block[2],block[3],'Ready Mixed Concrete','办公地址')
    if channel=='cima':
        for i,v in enumerate(values):
            products={'CEMENT INDUSTRIES OF MALAYSIA BERHAD':('Cement','办公地址'),
                      'NEGERI SEMBILAN CEMENT INDUSTRIES SDN BHD':('Cement','工厂地址'),
                      'UNIPATI CONCRETE SDN BHD':('Ready Mix Concrete','办公地址')}
            if v.upper() not in products or 'CEMENT DIVISION' not in values:
                continue
            if v.upper().startswith('UNIPATI') and 'READY-MIX CONCRETE DIVISION' not in values[max(0,i-4):i]:
                continue
            block=values[i+5:i+18]
            stop=next((j for j,w in enumerate(block) if w.lower().startswith('tel')),None)
            if stop and 'Malaysia' in block[stop-1] and not any('sdn bhd' in w.lower() for w in block[:stop]):
                product,label=products[v.upper()]
                add(v,' '.join(block[:stop]),block[stop],'',product,label)
    if channel=='acotec' and values and 'Acotec Sdn Bhd' in values[0]:
        for i,v in enumerate(values):
            if v=='(Business Support)' and i>=3 and 'Kuala Lumpur' in values[i-2]:
                add('Acotec Sdn Bhd',' '.join(values[i-3:i-1]),values[i-1],'','Precast Concrete Wall Panels')
                break
    if channel=='sabah':
        for i,v in enumerate(values):
            block=values[i:i+12]
            if (v=='CEMENT INDUSTRIES (SABAH) SDN BHD' and len(block)==12 and block[2]=='Address'
                    and block[8]=='Telephone' and block[10]=='Email' and 'Sabah' in block[7]):
                add(v,' '.join(block[3:8]),block[9],block[11],'Cement')
    return list({r['enterprise_id']:r for r in reversed(rows)}.values())


def correlate(previous, clients, websites):
    """A CREAM holder without its own usable address/contact remains a discovery result only."""
    facts={v['enterprise_id']:dict(enterprise_id=v['enterprise_id'],website=v) for v in websites}
    existing={v['enterprise_id']:v for v in previous+websites}
    def normal(name):
        return normalize_name(normalize_match_text(re.sub(r'\b([A-Z])\.(?=[A-Z]\.)',r'\1',name.upper())))
    indexes={}
    for key, row in existing.items():
        indexes.setdefault(normal(row['name']),set()).add(key)
    matched=set()
    unresolved=set()
    for client in clients:
        key=client['enterprise_id']
        if key not in existing:
            candidates=indexes.get(normal(client['name']),set())
            if len(candidates)!=1:
                unresolved.add(key)
                continue
            key=next(iter(candidates))
        matched.add(key)
        entry=facts.setdefault(key,dict(enterprise_id=key))
        entry.setdefault('registrations',[]).append(dict(client,source=URLS['cream']))
    return facts,len(matched),len(unresolved)


def supplement(baseline,facts):
    records={v['enterprise_id']:v for v in baseline}
    added=enriched=existing=0
    for key,fact in facts.items():
        site=fact.get('website')
        prior=records.get(key)
        if not prior and not site:
            continue
        row=dict(prior or site)
        row.pop('_routes',None)
        changed=False
        if not prior:
            added+=1
        elif site:
            for field in ('phone','email'):
                if not row[field] and site[field]:
                    row[field]=site[field]
                    row['field_sources']=dict(row.get('field_sources',{}),**{field:site['source']})
                    changed=True
        if prior:
            enriched+=int(changed)
            existing+=int(not changed)
        certs=fact.get('registrations',[])
        if certs:
            row['cream']=certs[-1]
        row['segments']=sorted(set(row.get('segments',[])+segments(*(r['product'] for r in certs))+
                                   (site.get('segments',[]) if site else [])))
        records[key]=row
    return list(records.values()),dict(added=added,enriched=enriched,existing=existing)


def additional_websites(raw,clients):
    """Join only labelled contacts belonging to the party making the business claim."""
    pages={}
    for route,body in raw.items():
        if route=='cream':
            continue
        text=Text()
        text.feed(body.decode('utf-8-sig',errors='replace'))
        pages[route]=text.parts
    rows=[]
    def part(seq,i):
        return seq[i] if 0<=i<len(seq) else ''
    def emit(route,name,address,tel,email='',product=None,work=None):
        key=stable_id('MY','company',normalize_name(normalize_match_text(name)))
        claim=next((r for r in clients if r['enterprise_id']==key),None)
        if not product and not claim:
            return
        telephone=phone(re.sub(r'^(?:tel(?:ephone)?|t|phone)\s*:\s*','',tel,flags=re.I))
        mail=(parse_email(email).normalized or '') if '@' in email else ''
        address=' '.join(address.split())
        if not address or not (telephone or mail):
            return
        supports=[route]
        if not product:
            supports.append('cream')
            product=claim['product']
        if work:
            supports.append(work)
        if not product_type(product):
            return
        rows.append(dict(enterprise_id=key,country_code='MY',name=name,phone=telephone,email=mail,
            product=product,company_type=product_type(product),segments=segments(product),
            address_type='企业联系地址',address=address,source=URLS[route],expiry='',_routes=supports))

    for route,values in pages.items():
        if not values:
            continue
        joined=' '.join(values).casefold()
        for i,v in enumerate(values):
            if route=='ame' and v=='Johor' and 'ame construction sdn. bhd.' in joined and part(values,i+3)=='TEL':
                if 'senai' in part(values,i+2).lower():
                    emit(route,'AME Construction Sdn Bhd',' '.join(values[i+1:i+3]),part(values,i+4),part(values,i-1))
            if route=='mgb_contact' and v.casefold()=='mgb sany (m) ibs sdn bhd' and 'Malaysia' in part(values,i+4):
                emit(route,v,' '.join(values[i+1:i+5]),part(values,i+5))
            if route=='terapan' and v=='Terapan Dinamik (M) Sdn Bhd' and part(values,i+3)=='Tel' and part(values,i+5)=='Email':
                emit(route,v,part(values,i+7),part(values,i+4),part(values,i+6))
            if route=='gmix' and v.startswith('G MIX INDUSTRIES SDN BHD (') and 'drymix mortar' in joined and 'Malaysia' in part(values,i+2):
                emit(route,'G Mix Industries Sdn Bhd',' '.join(values[i+1:i+3]),part(values,i+3),part(values,i+4),'Drymix Mortar')
            if route=='cmi' and v.startswith('No. 7, Jalan Sungai Jerluh') and 'construction material industry sdn. bhd.' in joined and 'technical mortar' in joined:
                emit(route,'Construction Material Industry Sdn Bhd',v,'',part(values,i+3),'Dry Mix Mortar')
            if route=='stresscon' and v=='CONTACT US' and 'concrete piles' in joined and part(values,i+4)=='Malaysia':
                emit(route,'Stresscon',' '.join(values[i+1:i+5]),part(values,i+6),part(values,i+5),'Prestressed Concrete Piles')
            if route=='geo' and v=='Get Direction' and 'geo sepakat engineering sdn bhd' in joined:
                work=' '.join(pages.get('geo_work',[])).lower()
                if 'geo sepakat engineering sdn bhd' in work and 'jet grouting' in work:
                    start=next((j for j in range(i-1,max(-1,i-5),-1) if values[j]=='Call us'),None)
                    if start is not None:
                        number=next((s for s in values[start+1:i] if phone(s)),'')
                        emit(route,'Geo Sepakat Engineering Sdn Bhd',part(values,i+1),number,product='Jet Grouting',work='geo_work')
            if route=='structural' and v=='Address' and 'structural works' in joined and part(values,i+2)=='Phone':
                work=' '.join(pages.get('structural_work',[])).lower()
                if 'structural works' in work and 'cement grouting' in work:
                    emit(route,'Structural Works',part(values,i+1),part(values,i+3),part(values,i+5),'Cement Grouting','structural_work')
            if route=='kl' and v=='map' and values[0]=='KL Geotechnics' and part(values,i+2).startswith('T:'):
                work=' '.join(pages.get('kl_work',[])).lower()
                if 'kl geotechnics sdn bhd' in work and 'jet grouting' in work:
                    emit(route,'KL Geotechnics Sdn Bhd',part(values,i+1),part(values,i+2),part(values,i+4),'Jet Grouting','kl_work')
            if route=='cepco_contact' and v=='Head Office' and values[0]=='CEPCO' and part(values,i+5)=='Malaysia':
                work=' '.join(pages.get('cepco',[])).lower()
                if 'concrete engineering products berhad' in work and 'spun concrete piles' in work:
                    emit(route,'Concrete Engineering Products Berhad',' '.join(values[i+1:i+6]),part(values,i+7),product='Prestressed Spun Concrete Piles',work='cepco')
    return rows
