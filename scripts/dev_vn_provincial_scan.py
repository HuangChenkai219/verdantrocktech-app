"""Provincial evidence projection and admission, executed by the normal manual VN task."""
from datetime import datetime,timedelta,timezone
from hashlib import sha256
from uuid import uuid4
import os
import json

import d4_workspaces as workspaces
from dev_vietnam import KIND
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.lead_collection.vn_provincial import reviewed
from verdantrock_leads.lead_collection.vn_provincial_match import match
from verdantrock_leads.lead_collection.vn_yellow import overlay
from verdantrock_leads.lead_collection.contracts import stable_id

LOCAL='reviewed_sonla'
SAMPLE_DIGEST='e93599b67f44032e9c137523bcd62870edc11b78af614df7a3d4d4b51e179e24'


def stage(provider,raw):
    """Explicitly reviewed local evidence. Keep pending links and other providers out of the cache."""
    if sha256(raw).hexdigest()!=SAMPLE_DIGEST:
        raise WorkerError('source_version_changed')
    with workspaces.file_lock(provider.owner.directory/'dev-standing-review.lock'):
        scope,actor=provider.authorize()
        provider.check(scope)
        data=json.loads(raw.decode('utf-8-sig'))
        observed=datetime.strptime(data['as_of'],'%Y-%m-%d').replace(tzinfo=timezone(timedelta(hours=8)))
        if not observed<=provider.worker.clock()<observed+timedelta(days=scope['retention_days']):
            raise WorkerError('source_rights')
        samples=[dict(id=r['id'],name=r['name'],row=reviewed(r)) for r in data['records'] if r['group']=='SL']
        body=json.dumps(samples,sort_keys=True).encode()
        previous=provider.cached(scope,LOCAL,720)
        if previous:
            if previous!=(observed,body):
                raise WorkerError('source_version_changed')
            return len(samples)
        provider.audit(scope,actor,str(uuid4()),provider.source+'_local',
                       dict(grant=scope['revision'],input_sha256=SAMPLE_DIGEST,body_sha256=sha256(body).hexdigest(),
                            observed=observed.isoformat(),count=len(samples)))
        key=stable_id('cidb-cache-v1',scope['revision'],LOCAL)
        path=provider.store_blob(scope,key,observed.isoformat().encode()+b'\n'+body)
        os.utime(path,(observed.timestamp(),observed.timestamp()))
        os.replace(path,provider.path(key))
        return len(samples)


def local(provider,scope,actor):
    hit=provider.cached(scope,LOCAL,720)
    if not hit:
        return None,[]
    observed,body=hit
    with provider.management.connect() as db:
        proof=db.execute("""SELECT 1 FROM objects WHERE kind=? AND owner=? AND json_extract(value,'$.grant')=?
            AND json_extract(value,'$.body_sha256')=? AND json_extract(value,'$.observed')=?""",
            (provider.source+'_local',actor.employee_id,scope['revision'],sha256(body).hexdigest(),observed.isoformat())).fetchone()
    if not proof:
        raise WorkerError('source_version_changed')
    return observed,json.loads(body)


from dev_vn_provincial import Provincial,SLUGS
from urllib.parse import urlencode


TERMS={'concrete':'bê tông','cement':'xi măng','mortar':'vữa','precast':'2395','brick':'gạch',
       'du':'Du Trang','hoa':'5500371724','binhan':'5500570039','producer':'sản xuất vật liệu xây dựng'}


class Portal(Provincial):
    """Public embedded views linked by the portal have separate path and page receipts."""
    def endpoint(self,key):
        if key=='production_catalog':
            return 'https://data.sonla.gov.vn/iframe/du-lieu?field_id=45'
        if key=='production_search':
            return 'https://data.sonla.gov.vn/list-data?'+urlencode({'field_id':45,'key_word':TERMS['producer']})
        if key.startswith('search_'):
            parts=key.split('_')
            if (len(parts)!=4 or parts[1] not in ('enterprises','registration') or parts[2] not in TERMS
                    or not parts[3].isdigit() or not 1<=int(parts[3])<=500):
                raise WorkerError('authorization_scope')
            return 'https://data.sonla.gov.vn/detail_data/'+SLUGS[parts[1]]+'?'+urlencode({
                'per_page':10,'key_word':TERMS[parts[2]],'page':parts[3]})
        if key.startswith('phone_') and key in getattr(self,'authorized_lookups',set()):
            tax=key[6:]
            if len(tax)==10 and tax.isascii() and tax.isdigit():
                return 'https://data.sonla.gov.vn/detail_data/'+SLUGS['enterprises']+'?'+urlencode({
                    'per_page':10,'key_word':tax,'page':1})
        if not key.startswith('embedded_'):
            return super().endpoint(key)
        group=key.removeprefix('embedded_')
        url=super().endpoint(group)
        return url.replace('/detail_data/','/iframe/detail_data/',1)


def admit(provider,scope,actor,materials,run_id,entries,stats,update,*,preview=False):
    """Reconcile all live references including held identities. Keep grants and follow-ups separate."""
    stored=materials.yellow.stored(actor)
    prior={r['enterprise_id']:r for r in materials.combined(materials.active(),materials.yellow.active(),
                                                           True,include_held=True)}
    bulletin=provider is materials
    own={r['enterprise_id']:r for r in provider.read(include_held=True)} if bulletin else provider.read()
    active=prior.copy()
    changed={}
    origin={}
    seen_at={}
    for row,observed,lane in entries:
        if not (row and all(row.get(k) for k in ('name','address','address_type','segments','company_type'))
                and (row.get('phone') or row.get('email'))):
            stats['review']+=1
            continue
        key=match(row,active.values())
        if key=='review':
            stats['review']+=1
            continue
        if not key:
            key=row['enterprise_id']
            if key in stored or key in changed:
                if not row.get('tax_id') or not active.get(key,{}).get('tax_id'):
                    stats['review']+=1
                    continue
                key=stable_id('VN','tax',row['tax_id'])
                if key in stored or key in changed:
                    stats['review']+=1
                    continue
        if key in changed:
            stats['overlap']+=1
        candidate=dict(row,enterprise_id=key)
        before=changed.get(key)
        merged=overlay(before,candidate)
        if before:
            for attr in ('notices','aliases'):
                merged[attr]=list(dict.fromkeys(before.get(attr,[])+candidate.get(attr,[])))
            for field in ('phone','email'):
                if not before.get(field) and candidate.get(field):
                    merged.setdefault('field_sources',{})[field]=candidate.get('field_sources',{}).get(field,candidate['source'])
        changed[key]=merged
        active[key]=overlay(prior.get(key),merged)
        seen_at[key]=min(seen_at.get(key,observed),observed)
        origin.setdefault(key,lane)

    refs={}
    added=existing=enriched=0
    for eid,row in changed.items():
        old=own.get(eid)
        master=stored.get(eid,{})
        # A partial refresh must not remove active evidence or change an established corporate tax ID.
        if old and (not set(old['sources'])<=set(row['sources']) or any(
                old.get(k) and not row.get(k) for k in ('phone','email','tax_id'))):
            existing+=1
            continue
        observed=seen_at[eid]
        until=min(observed+timedelta(days=scope['retention_days']),datetime.fromisoformat(scope['valid_until']))
        if not observed<=provider.worker.clock()<until:
            raise WorkerError('source_rights')
        body=json.dumps(row,sort_keys=True).encode()
        digest=sha256(body).hexdigest()
        if not master:
            added+=1
            stats['added_by'][origin[eid]]+=1
        elif any(not prior.get(eid,{}).get(k) and row.get(k) for k in ('tax_id','phone','email')):
            enriched+=1
        else:
            existing+=1
        previous=master if bulletin else master.get('provincial_ref')
        if previous and previous.get('maintenance') and datetime.fromisoformat(previous['until'])>=until:
            continue
        if old and previous['sha256']==digest and previous['until']==until.isoformat():
            continue
        if preview:
            refs[eid]=None
            continue
        path=provider.store_blob(scope,eid,body)
        os.utime(path,(observed.timestamp(),observed.timestamp()))
        ref=dict(grant=scope['revision'],file=path.stem,until=until.isoformat(),sha256=digest,run=run_id)
        if bulletin:
            refs[eid]=dict(master,enterprise_id=eid,country_code='VN',provider=provider.source,**ref)
        else:
            refs[eid]=dict(master,enterprise_id=eid,country_code='VN',provincial_ref=ref)
    result=dict(id=run_id,added=added,enriched=enriched,existing=existing,writes=len(refs),targets=len(changed),
                requests=stats['requests'],failures=stats['pending'],provincial=stats)
    if preview or not refs:
        return result
    provider.check(scope)
    update('admitting',len(refs))
    def commit(db):
        with provider.worker.store.connect() as con:
            provider.worker._emergency_gate(con,provider.source)
        for eid,ref in refs.items():
            if datetime.fromisoformat((ref if bulletin else ref['provincial_ref'])['until'])<=provider.worker.clock():
                raise WorkerError('source_rights')
            record=db.execute('SELECT * FROM objects WHERE kind=? AND natural_key=?',(KIND,eid)).fetchone()
            if record:
                if record['owner']!=actor.employee_id or json.loads(record['value'])!=stored.get(eid):
                    raise WorkerError('authorization_scope')
                provider.management._update(db,provider.management._row(record),ref)
            elif eid not in stored:
                provider.management._insert(db,KIND,actor.employee_id,ref,eid)
            else:
                raise WorkerError('source_version_changed')
        return result
    return provider.command(scope,actor,run_id,provider.source+'_formal_admit',dict(refs=refs),commit)


def _page_count(text):
    import re
    return max([int(n) for n in re.findall(r'(?:\?|&amp;|&)page=([0-9]+)',text)] or [1])


def _receipt_index(provider,actor):
    with provider.management.connect() as db:
        return {(k,digest):usage for k,digest,usage in db.execute("""
            SELECT json_extract(value,'$.channel'),json_extract(value,'$.body_sha256'),json_extract(value,'$.usage_id')
            FROM objects WHERE kind=? AND owner=? AND json_extract(value,'$.http_status')=200""",
            (provider.source+'_receive',actor.employee_id))}


def collect(provider,scope,actor,run_id,plan,update,*,cache_only=False):
    from verdantrock_leads.lead_collection.vietnam import fold
    from verdantrock_leads.lead_collection.vn_provincial import parse_table,registration
    import re
    receipts=_receipt_index(provider,actor)
    with provider.worker.store.connect() as db:
        blocked={r[0] for r in db.execute("""SELECT operation FROM provider_usage WHERE provider=?
            AND (status IN ('reserved','UNKNOWN') OR (status!='ok' AND created_at>=?))""",
            (provider.source,(provider.worker.clock()-timedelta(days=1)).isoformat()))}
    fetch,attempts=provider.fetcher(scope,actor,run_id,update)
    failed={}
    tables={}
    observations={}
    stamps={}
    counts={}
    duplicates=0
    cached=0
    halted=False
    def read(key):
        nonlocal cached,duplicates,halted
        if key in tables or key in failed:
            return 1
        hit=provider.cached(scope,key,720)
        reused=bool(hit)
        if not hit and (cache_only or halted or key in blocked or len(attempts)>=60):
            failed[key]='unavailable' if key in blocked else 'pending'
            return 1
        elif not hit:
            try:
                fetch(key)
            except WorkerError as exc:
                if exc.code not in ('request_budget','api_http_error','provider_error','task_timeout',
                                    'response_limit','unsafe_resume','response_format'):
                    raise
                failed[key]=exc.code
                if exc.code in ('request_budget','api_http_error','provider_error','task_timeout'):
                    halted=True
                return 1
            hit=provider.cached(scope,key,720)
            receipts.update(_receipt_index(provider,actor))
        stamp,raw=hit
        ticket=receipts.get((key,sha256(raw).hexdigest()))
        if not ticket:
            raise WorkerError('source_version_changed')
        url=provider.endpoint(key)
        if key.startswith('phone_'):
            group,num='enterprises',1
        else:
            parts=key.removeprefix('embedded_').removeprefix('search_').split('_')
            group,num=parts[0],int(parts[-1])
        try:
            text=raw.decode('utf-8-sig')
            if group in ('enterprises','registration') and key.startswith(('phone_','search_')) and (
                'form_detail_data' in text and 'table-bordered' in text and not re.search(r'<td\b',text)):
                rows=[]
            else:
                rows=parse_table(raw,group,num)
            # Serial numbers can advance even when the underlying result page repeats.
            tokens=tuple(tuple(r[1:]) for r in rows)
            signature=sha256(repr(tokens).encode()).hexdigest()
            family=key.rsplit('_',1)[0]
            if rows and (family,signature) in stamps:
                raise ValueError('identical result page')
            stamps[family,signature]=num
        except ValueError:
            if not cache_only:
                with provider.management.connect() as db:
                    known=db.execute("SELECT 1 FROM objects WHERE kind=? AND owner=? AND json_extract(value,'$.usage')=?",
                                     (provider.source+'_reject',actor.employee_id,ticket)).fetchone()
                if not known:
                    provider.reject(scope,actor,run_id,ticket)
            failed[key]='format'
            return 1
        cached+=int(reused)
        observations[url]=stamp
        tables[key]=(group,url,rows)
        counts.setdefault(group,[0,0])
        counts[group][0]+=1
        counts[group][1]+=len(rows)
        update('reading',len(tables))
        return _page_count(text)

    # A 404 on the original dataset must not block the other provincial datasets.
    with provider.management.connect() as db:
        absent={r[0] for r in db.execute("""SELECT json_extract(value,'$.channel') FROM objects
            WHERE kind=? AND owner=? AND json_extract(value,'$.http_status')=404""",
            (provider.source+'_receive',actor.employee_id))}
    for key in plan:
        if key.startswith('production_'):
            if 'embedded_'+key in absent:
                failed[key]='directory_unavailable'
            else:
                read('embedded_'+key)
        elif key=='enterprises_12':
            read('embedded_enterprises_12')
        elif key!='conformity_1':
            read(key)
    last=read('conformity_1')
    for page in range(2,min(last,500)+1):
        read('conformity_'+str(page))
    # Archive hints seed discovery. Never resolve an enterprise by its position in a table.
    for page in (377,293,46,399,395,258):
        read('registration_'+str(page))
    for term in ('concrete','cement','brick','mortar','du','hoa','binhan'):
        prefix='search_registration_'+term+'_'
        last=read(prefix+'1')
        for page in range(2,min(last,500)+1):
            read(prefix+str(page))
    for term in ('concrete','cement','du'):
        prefix='search_enterprises_'+term+'_'
        last=read(prefix+'1')
        for page in range(2,min(last,500)+1):
            read(prefix+str(page))

    def records():
        return [r for group,url,rows in tables.values() if group in ('registration','enterprises')
                for cells in rows if (r:=registration(cells,url,contact=group=='enterprises'))]
    register=records()
    phones={r['tax_id'] for r in register if r['phone']}
    lookups={r['tax_id']:bool(r['email']) for r in register if len(r['tax_id'])==10 and r['tax_id'] not in phones
             and re.search(r'\bsan xuat (?:be tong|xi mang)\b',fold(r['business']))}
    provider.authorized_lookups={'phone_'+tax for tax in lookups}
    for tax in sorted(lookups,key=lookups.get):
        read('phone_'+tax)
    unique={}
    for r in records():
        signature=(r['tax_id'],r['name'],r['address'],r['phone'],r['email'],r['business'])
        if signature in unique:
            duplicates+=1
        unique.setdefault(signature,r)
    notices=[(cells,url) for group,url,rows in tables.values() if group=='conformity' for cells in rows]
    return (list(unique.values()),notices,observations,
            dict(pages=len(tables),records=sum(v[1] for v in counts.values()),by_group=counts,
                 requests=len(attempts),pending=len(failed),unavailable=failed,cached=cached,register_repeats=duplicates))


def project(register,notices,observations,local_stamp,samples,stats):
    from verdantrock_leads.lead_collection.vn_provincial import disclosures,join_register,registered_producers
    declared,excluded,repeats,review=disclosures(notices)
    missing=set()
    producers=registered_producers(register,missing=missing)
    entries=[]
    online=[]
    stats.update(review=review,excluded=excluded,notice_repeats=repeats,local=len(samples),overlap=0,
                 added_by=dict(declarations=0,register=0,sample=0),sample_status={},unique_notices=len(notices)-repeats)
    for lane,rows in [('declarations',declared),('register',producers)]:
        for row in rows:
            row=join_register(row,register)
            if lane=='register' and row['company_type']=='混凝土及水泥制品生产' and any(
                    r.get('notices') and r.get('tax_id')==row['tax_id'] for r in online):
                continue
            online.append(row)
            entries.append((row,min(observations[s] for s in row['sources']),lane))

    for record in samples:
        row=record['row']
        if not row:
            # A separate legal entity can be proved by a declaration and register.
            # Never import a candidate phone, tax number or site from pending_link.
            independent=any(r.get('tax_id')=='5500647161' and '60/TB-SKHCN' in r.get('notices',[])
                            for r in online) if record['id']=='S41' else False
            stats['sample_status'][record['id']]='independent_declaration' if independent else 'unresolved'
            stats['review']+=int(not independent)
            continue
        linked=match(row,online)
        if linked=='review':
            stats['review']+=1
            stats['sample_status'][record['id']]='unresolved'
            continue
        stats['sample_status'][record['id']]='online' if linked else 'local_business'
        enriched=join_register(row,register)
        if linked and any(r['enterprise_id']==linked and r.get('tax_id')==row.get('tax_id')
                          and set(enriched['segments'])<=set(r['segments'])
                          and all(not enriched.get(k) or r.get(k) for k in ('phone','email')) for r in online):
            continue
        # Use contemporaneous government contact evidence in preference to the local snapshot.
        for rec in register:
            if rec['tax_id']==row['tax_id'] and rec['phone'] and rec['source'] in enriched['sources']:
                enriched['phone']=rec['phone']
                enriched['field_sources']['phone']=rec['source']
                break
        entries.append((enriched,min([local_stamp]+[observations[s] for s in enriched['sources'] if s in observations]),'sample'))
    qualified={row['tax_id'] for row,_,_ in entries if row.get('tax_id')}
    stats['missing_contact']=len(missing-qualified)
    stats['register_non_target']=len({r['tax_id'] for r in register if r['business']}-qualified-missing)
    stats['review']+=stats['missing_contact']
    return entries


def run(provider,scope,actor,materials,plan,update,*,preview=False):
    provider=Portal(provider.owner,provider.connection,provider.verify)
    provider.check(scope)
    run_id=str(uuid4())
    register,notices,observed,stats=collect(provider,scope,actor,run_id,plan,update,cache_only=preview)
    local_stamp,samples=local(provider,scope,actor)
    entries=project(register,notices,observed,local_stamp,samples,stats)
    update('matching',len(entries))
    result=admit(provider,scope,actor,materials,run_id,entries,stats,update,preview=preview)
    if materials.active():
        extra=retained_bulletin(materials,update,preview=preview)
        if extra:
            for k in ('added','enriched','existing','writes','targets'):
                result[k]+=extra[k]
            stats['dong_nai']=dict(extra['provincial']['pdf'],id=extra['id'],added=extra['added'],
                                   writes=extra['writes'],review=extra['provincial']['review'])
            stats['review']+=extra['provincial']['review']
    return result


BULLETIN='https://kinhtexaydung.gov.vn/wp-content/uploads/2026/12/Thang-11-GVL-Dong-Nai.pdf'


def retained_bulletin(materials,update,*,preview=False):
    """The Institute PDF stays with its original grant and original receipt."""
    from dev_vietnam import channel_of
    from verdantrock_leads.lead_collection.vn_dongnai import parse
    scope,actor=materials.authorize()
    key=channel_of(BULLETIN)
    materials.found[key]=BULLETIN
    hit=materials.cached(scope,key,720)
    if not hit:
        return None
    observed,raw=hit
    digest=sha256(raw).hexdigest()
    if (key,digest) not in _receipt_index(materials,actor):
        raise WorkerError('source_version_changed')
    cache=stable_id('vn-pdf-grout-v1',scope['revision'],key,digest,observed.isoformat())
    file=materials.path(cache)
    if file.is_file():
        rows,stats=json.loads(materials.load_blob(scope,cache,cache))
    else:
        rows,stats=parse(raw,BULLETIN)
        if not preview:
            body=json.dumps([rows,stats],sort_keys=True).encode()
            tmp=materials.store_blob(scope,cache,body)
            os.utime(tmp,(observed.timestamp(),observed.timestamp()))
            os.replace(tmp,file)
    stats=dict(pdf=stats,requests=0,pending=0,review=0,overlap=0,added_by=dict(bulletin=0))
    entries=[(r,observed,'bulletin') for r in rows]
    return admit(materials,scope,actor,materials,str(uuid4()),entries,stats,update,preview=preview)
