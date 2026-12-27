"""Local company facts. Separate from acquisition grants, transport caches and CRM notes."""
from contextlib import contextmanager
from datetime import datetime,timezone,timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from threading import RLock
from urllib.parse import urlsplit
from uuid import UUID

from verdantrock_leads.b2b_sources.acra.pinned_csv_evidence import _protect,_unprotect


def encode(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def entropy(binding):
    return b'VerdantRock.Enterprise.v1:'+sha256(binding.encode()).digest()


def unseal(path,binding):
    if path.resolve()!=path.absolute() or path.stat().st_nlink!=1:raise ValueError('unsafe_archive')
    try:
        return json.loads(_unprotect(path.read_bytes(),entropy(binding)))
    except Exception as error:
        raise ValueError('archive_unreadable') from error


def seal(path,binding,value):
    """Only create a new file. The caller publishes it after authenticated readback."""
    if path.resolve()!=path.absolute():raise ValueError('unsafe_archive')
    packet=_protect(encode(value),entropy(binding))
    with path.open('xb') as out:
        out.write(packet)
        out.flush()
        os.fsync(out.fileno())
    if encode(unseal(path,binding))!=encode(value):raise ValueError('archive_mismatch')
    return sha256(packet).hexdigest()


# Product IDs come from the host's verified admissions, never from a WebView.
PRODUCTS={'cn':{'cn_gd_six'},'sg':{'sg_bca'},'my':{'myhijau','my_official'},
          'vn':{'vn_materials','vn_yellowpages'}}
BASIC={'name','address','address_type','company_type','segments','phone','phones','email','website',
       'province','city','cities','tax_id','uscc','registration_id','sites','site_types','attribution',
       'product','source','sources','field_sources','as_of','expiry','certificate_status','evidence_type'}
FIELDS={'name':'name','address':'address','industry':'company_type','website':'website'}
EXTRA_IDS={'cn':'uscc','vn':'tax_id','sg':'registration_id'}
DB_NAME='company-records.sqlite3'


def time_value(value):
    parsed=datetime.fromisoformat(value)
    if parsed.tzinfo is None:raise ValueError('archive_time')
    return parsed.astimezone(timezone.utc)


def expand(fields):
    result=set(fields)
    for group in [{'phone','phones'},{'address','address_type','sites','site_types'},
                  {'company_type','product','segments'},{'uscc','registration_id','tax_id'}]:
        if result&group:result.update(group)
    return result


def redact(row,fields):
    denied=expand(fields)
    out={k:v for k,v in row.items() if k not in denied}
    if denied:
        out.pop('sources',None)
        if 'profile_meta' in out:
            out['profile_meta']={k:v for k,v in out['profile_meta'].items() if k not in denied}
        out['field_sources']={k:v for k,v in out.get('field_sources',{}).items() if k not in denied}
    return out


def complete(row):
    return all(row.get(k) for k in ('name','address','address_type','company_type')) and bool(
        row.get('phone') or row.get('email') or row.get('phones'))


def org_fields(cc,row):
    # Published company facts only. Do not put directory response payloads in the master.
    if (row.get('country_code')!=cc.upper() or row.get('held') or row.get('identity_conflict')
            or row.get('private') or row.get('paid') or row.get('restricted')):return {}
    approved={k:v for k,v in row.items() if k in BASIC and v is not None}
    for k,v in approved.items():
        if k in ('segments','phones','cities','sources','sites'):
            if not isinstance(v,list) or not all(isinstance(x,str) for x in v):return {}
        elif k in ('field_sources','site_types'):
            if not isinstance(v,dict) or any(not isinstance(x,str) for x in v.values()):return {}
        elif not isinstance(v,str):return {}
    for url in [approved.get('source',''),*approved.get('sources',[]),*approved.get('field_sources',{}).values()]:
        parsed=urlsplit(url)
        if parsed.username or parsed.password or any(x in parsed.query.casefold() for x in
                ('token=','signature=','x-amz-','access_key=','password=')):return {}
    if cc=='cn' and 'uscc' in approved:
        from verdantrock_leads.lead_collection.cn_identity import credit_code
        approved['uscc']=credit_code(approved['uscc'])
    if cc=='vn' and 'tax_id' in approved:
        from verdantrock_leads.lead_collection.vn_yellow import tax_number
        approved['tax_id']=tax_number(approved['tax_id'])
    if cc=='sg' and 'profile_meta' in row:
        approved['profile_meta']=row['profile_meta']
    approved=redact(approved,set(row.get('private_fields',[]))|set(row.get('restricted_fields',[])))
    if not complete(approved) or not approved.get('source'):return {}
    return approved


def company_key(cc,row):
    entity=str(UUID(row['enterprise_id']))
    return str(UUID(row['id'])) if cc=='sg' else cc+':'+entity


def checked(path):
    path=Path(path).absolute()
    if path.resolve()!=path or (path.exists() and (not path.is_file() or path.stat().st_nlink!=1)):
        raise ValueError('unsafe_archive')
    return path


class CompanyRecords:
    """Versioned encrypted local projections. The database holds no source responses or login state."""
    def __init__(self,path,binding,clock=None):
        self.path=checked(path)
        self.binding=binding
        self.clock=clock or (lambda:datetime.now(timezone.utc))
        self.lock=RLock()
        self.cache={}
        self.identity=self.path.stat().st_ino
        with self.connect() as db:
            marker=db.execute('SELECT sealed FROM owner').fetchone()
            if not marker or self.open('owner',marker[0])!={'version':1,'binding':binding}:
                raise ValueError('archive_owner')

    @classmethod
    def create(cls,path,binding,clock=None):
        path=checked(path)
        marker=_protect(encode(dict(version=1,binding=binding)),entropy(binding+':owner'))
        with path.open('xb'):pass
        db=sqlite3.connect(path)
        try:
            db.executescript('''
                BEGIN IMMEDIATE;
                CREATE TABLE owner(sealed BLOB NOT NULL);
                CREATE TABLE facts(seq INTEGER PRIMARY KEY,market TEXT NOT NULL,key TEXT NOT NULL,
                    revision TEXT NOT NULL,sealed BLOB NOT NULL,UNIQUE(key,revision));
                CREATE INDEX version_order ON facts(market,key,seq);
                CREATE TABLE restrictions(seq INTEGER PRIMARY KEY,key TEXT NOT NULL,sealed BLOB NOT NULL);
                CREATE INDEX restriction_key ON restrictions(key);
            ''')
            db.execute('INSERT INTO owner VALUES(?)',(marker,))
            db.commit()
        finally:db.close()
        return cls(path,binding,clock)

    @contextmanager
    def connect(self,write=False):
        if checked(self.path).stat().st_ino!=self.identity:raise ValueError('archive_identity')
        with self.lock:
            db=sqlite3.connect(self.path.as_uri()+('?mode=rw' if write else '?mode=ro'),uri=True,timeout=10)
            try:
                if write:
                    db.execute('PRAGMA secure_delete=ON')
                    db.execute('BEGIN IMMEDIATE')
                else:
                    db.execute('PRAGMA query_only=ON')
                    db.execute('BEGIN')
                yield db
                db.commit()
            finally:db.close()

    def open(self,key,value):
        try:return json.loads(_unprotect(value,entropy(self.binding+':'+key)))
        except Exception as exc:raise ValueError('archive_authentication') from exc

    def protect(self,key,value):
        return _protect(encode(value),entropy(self.binding+':'+key))

    def observe(self,cc,pairs):
        prepared=[]
        for row,meta in pairs:
            if meta['source'] not in PRODUCTS.get(cc,set()):continue
            withdrawal=(set(row.get('private_fields',[]))|set(row.get('restricted_fields',[])))&BASIC
            if row.get('private') or row.get('restricted'):withdrawal=BASIC
            if withdrawal:
                self.restrict(company_key(cc,row),withdrawal,'source field withdrawal')
            fields=org_fields(cc,row)
            if not fields:continue
            key=company_key(cc,row)
            if time_value(meta['first'])>time_value(meta['verified']) or time_value(meta['verified'])>self.clock():
                raise ValueError('archive_time')
            data=dict(fields=fields,entity=row['enterprise_id'],source=meta['source'],first=meta['first'],
                      verified=meta['verified'],revision=meta['revision'])
            prepared.append((key,data))
        if not prepared:return 0
        changed=0
        with self.connect(True) as db:
            for key,data in prepared:
                rev=data['revision']
                prev=db.execute('SELECT revision,sealed FROM facts WHERE key=? ORDER BY seq DESC LIMIT 1',(key,)).fetchone()
                if prev:
                    if prev[0]==rev:continue
                    old=self.open(key+':'+prev[0],prev[1])
                    if time_value(old['verified'])>time_value(data['verified']):continue
                    if old['entity']!=data['entity']:raise ValueError('identity_conflict')
                    code=EXTRA_IDS.get(cc)
                    if code and old['fields'].get(code) and data['fields'].get(code) and old['fields'][code]!=data['fields'][code]:
                        raise ValueError('identity_conflict')
                    data['first']=old['first']
                denied=self._denied(db,key,self.clock(),False)
                data['fields']=redact(data['fields'],denied)
                if not complete(data['fields']):continue
                sealed=self.protect(key+':'+rev,data)
                n=db.execute('INSERT OR IGNORE INTO facts(market,key,revision,sealed) VALUES(?,?,?,?)',
                             (cc,key,rev,sealed)).rowcount
                changed+=n
                if n:self.cache.pop(key,None)
        return changed

    def restrict(self,key,fields,reason,until=None,*,crm_only=False):
        """Trusted local policy input. No caller-supplied fields on any HTTP or marking request."""
        if not reason.strip() or not fields or set(fields)-BASIC:raise ValueError('field_scope')
        at=until or self.clock()
        if at.tzinfo is None:raise ValueError('archive_time')
        doc=dict(fields=sorted(fields),reason=reason,effective=at.isoformat(),crm_only=crm_only)
        with self.connect(True) as db:
            if expand(fields)<=self._denied(db,key,at,crm_only):return
            db.execute('INSERT INTO restrictions(key,sealed) VALUES(?,?)',(key,self.protect(key+':rule',doc)))
            self.cache.pop(key,None)
        self.enforce()

    def _denied(self,db,key,at,crm):
        fields=set()
        for sealed, in db.execute('SELECT sealed FROM restrictions WHERE key=?',(key,)):
            rule=self.open(key+':rule',sealed)
            if (crm or not rule['crm_only']) and time_value(rule['effective'])<=at:
                fields.update(rule['fields'])
        return expand(fields)

    def enforce(self):
        """Remove only specifically expired fields, including old versions. No blanket age cutoff."""
        with self.connect(True) as db:
            for key, in db.execute('SELECT DISTINCT key FROM restrictions').fetchall():
                expired=self._denied(db,key,self.clock(),False)
                if not expired:continue
                for seq,rev,blob in db.execute('SELECT seq,revision,sealed FROM facts WHERE key=?',(key,)).fetchall():
                    doc=self.open(key+':'+rev,blob)
                    safe=redact(doc['fields'],expired)
                    if safe!=doc['fields']:
                        doc['fields']=safe
                        db.execute('UPDATE facts SET sealed=? WHERE seq=?',(self.protect(key+':'+rev,doc),seq))
                        self.cache.pop(key,None)

    def _read(self,db,key,at,crm,restricted=None):
        data=db.execute('SELECT revision,sealed FROM facts WHERE key=? ORDER BY seq DESC LIMIT 1',(key,)).fetchone()
        if not data:return None
        rev,blob=data
        token=sha256(blob).digest()
        if key not in self.cache or self.cache[key][0]!=token:
            version=self.open(key+':'+rev,blob)
            history=[version if version_id==rev else self.open(key+':'+version_id,payload) for version_id,payload in db.execute(
                'SELECT revision,sealed FROM facts WHERE key=? ORDER BY seq DESC LIMIT 12',(key,))]
            self.cache[key]=(token,version,[dict(at=v['verified'],source=v['source']) for v in history])
        _,version,history=self.cache[key]
        denied=self._denied(db,key,at,crm)
        if restricted is not None and denied:restricted.add(key)
        fields=redact(version['fields'],denied)
        if not fields.get('name') or not crm and not complete(fields):return None
        cc=key[:2] if ':' in key else 'sg'
        return dict(fields,country_code=cc.upper(),enterprise_id=version['entity'],company_record=True,
            first_seen=version['first'],verified_at=version['verified'],history=history,
            freshness='review' if at-time_value(version['verified'])>=timedelta(days=90) else 'current')

    def get(self,key,*,at=None,crm=False):
        with self.connect() as db:return self._read(db,key,at or self.clock(),crm)

    def directory(self,cc,ids=None,*,restricted=None):
        result={}
        with self.connect() as db:
            at=self.clock()
            for key, in db.execute('SELECT DISTINCT key FROM facts WHERE market=? ORDER BY key',(cc,)):
                if ids is not None and key.split(':')[-1] not in ids:continue
                result[key]=self._read(db,key,at,False,restricted)
        return result

    def projection(self,key,purpose='crm'):
        cc=key[:2] if ':' in key else 'sg'
        def deny(reason):
            return dict(country_code=cc.upper(),eligible=False,blocked_reason=reason,prefills={})
        if purpose!='crm':return deny('source_fields_denied')
        row=self.get(key,crm=True)
        if not row:return deny('source_not_available')
        fields=dict(FIELDS,registration_id=EXTRA_IDS.get(cc,''))
        values={k:row[col] for k,col in fields.items() if col and row.get(col)}
        primary=row.get('source','')
        origins=row.get('field_sources',{})
        basis={k:urlsplit(origins.get(fields[k],primary)).hostname or '企业公开资料' for k in values}
        contact={k:row[k] for k in ('phone','email','phones','website','freshness','verified_at') if row.get(k)}
        return dict(country_code=cc.upper(),enterprise_id=key if cc!='sg' else row['enterprise_id'],
            business_fields=contact,
            directory_visible=bool(self.get(key)),eligible=True,reference_only=True,prefills=values,field_basis=basis,
            provenance=dict(kind='company_facts',lead_id=key,admission=row['enterprise_id'],verified=row['verified_at']))


    def has(self,key):
        with self.connect() as db:
            return db.execute('SELECT 1 FROM facts WHERE key=? LIMIT 1',(key,)).fetchone() is not None

    def merge(self,cc,current,proofs,*,public=None,ids=None):
        """Only consume a verified projection. Missing source files are not withdrawals."""
        records=current if public is None else public
        approved=[(r,proofs[r['enterprise_id']]) for r in records if r['enterprise_id'] in proofs
                  and not proofs[r['enterprise_id']].get('held')]
        self.observe(cc,approved)
        visible={}
        for item in current:
            if any(item.get(k) for k in ('held','identity_conflict','private','restricted')):continue
            protected=set(item.get('restricted_fields',[]))|set(item.get('private_fields',[]))
            key=company_key(cc,item)
            if protected and not self.has(key):continue
            clean=redact(item,protected)
            if complete(clean):visible[company_key(cc,item)]=clean
        restricted=set()
        for key,row in self.directory(cc,ids,restricted=restricted).items():
            identity=key[3:]
            if not row or proofs.get(identity,{}).get('held'):
                visible.pop(key,None)
                continue
            live=visible.get(key,{})
            # Time-bound certificates and map-only context never become master fields.
            if key not in restricted:
                if cc=='my' and live and public is not None:
                    # Preserve the approved MY directory address and its provenance
                    # together. Only public enters observe(); CRM reads that store.
                    row={**{k:row[k] for k in ('company_record','freshness','history','verified_at','first_seen')},
                         **{k:v for k,v in live.items() if k in BASIC or k in ('country_code','enterprise_id')}}
                for aux in ('cidb','cream','_address_context','_official_site','listing_product'):
                    if aux in live:row[aux]=live[aux]
            visible[key]=row
        return [r for r in visible.values() if (ids is None or r['enterprise_id'] in ids)
                and not proofs.get(r['enterprise_id'],{}).get('held')]

    def restricted(self,key):
        with self.connect() as db:return bool(self._denied(db,key,self.clock(),False))

    @staticmethod
    def sg_fields(view,uen):
        profile=view.get('profile_fields') or []
        if not profile or any(f['source_provider']!='sg_bca' for f in profile):return {}
        columns={'address':'address','company_type':'company_type','business_contact':'phone'}
        data=dict(id=view['id'],enterprise_id=view['enterprise_id'],name=view['name'],country_code='SG',
            registration_id=uen,source=profile[0]['source_url'],attribution='BCA · Listing of Registered Contractors',
            profile_meta={},field_sources={})
        for f in profile:
            name=columns.get(f['field'])
            if not name or not f.get('value'):continue
            if name not in data:
                data[name]=f['value']
                if name=='address':data['address_type']=f['address_type']
                data['field_sources'][name]=f['source_url']
            data['profile_meta'].setdefault(name,[]).append({k:f[k] for k in ('field','source_provider',
                'observed_at','address_type','source_url','evidence_id','destination_review_id','value')})
        return data if complete(data) else {}

    def observe_sg(self,view,info,uen):
        data=self.sg_fields(view,uen)
        return self.observe('sg',[(data,info)]) if data else 0

    def sg_view(self,key):
        return self._sg_fields(self.get(key))

    @staticmethod
    def _sg_fields(current):
        if not current:return None
        profile=[f for k,items in current['profile_meta'].items() if current.get(k) for f in items]
        if len(profile)<3:return None
        return dict(name=current['name'],profile_fields=profile,
            **{k:current[k] for k in ('company_record','first_seen','verified_at','freshness','history','attribution')})



def account_binding(directory,employee):
    payload=[directory.name,employee['id'],employee['value']['subject']]
    return sha256(encode(payload)).hexdigest()


def installed(directory,employee):
    path=directory/DB_NAME
    if not path.exists():return None
    if not path.is_file():raise ValueError('unsafe_archive')
    return CompanyRecords(path,account_binding(directory,employee))


class RegionalDirectory:
    """Read archived public facts plus the separately authorized live-only layers."""
    def __init__(self,records,owner,verify,read):
        self.store=records
        self.owner=owner
        self.verify=verify
        self.read=read

    def proofs(self,cc):
        with self.owner.service.connect() as db:
            user=self.verify(db)
            if not user:raise ValueError('owner_session_required')
            output={}
            for r in db.execute('SELECT natural_key,created_at,updated_at,value,revision FROM objects WHERE kind=? AND owner=?',
                                ('formal_lead_admission_'+cc,user['id'])):
                value=json.loads(r[3])
                source=value.get('provider')
                if cc=='my' and source in {'cream','cidb'}:source='my_official'
                if cc=='vn' and value.get('yellow_ref') and not source:source='vn_yellowpages'
                output[r[0]]=dict(first=r[1],verified=r[2],revision=str(r[4])+':'+sha256(encode(value)).hexdigest(),
                                  source=source,held=bool(value.get('held')))
            return output

    def rows(self,cc,*,only_ids=None,map_context=False,live=None):
        from verdantrock_leads.worker.contracts import WorkerError
        proofs=self.proofs(cc)
        try:
            current=live if live is not None else self.read(cc,only_ids=only_ids,map_context=map_context)
        except (OSError,WorkerError,sqlite3.Error):
            if not self.store.directory(cc):raise
            current=[]
        # Do not grant permanent storage of a restricted overlay just because its
        # company also appears in a separately permitted directory.
        if cc in ('my','vn'):
            try:public=self.read(cc,only_ids=only_ids,public=True)
            except (OSError,WorkerError,sqlite3.Error):public=[]
        else:public=current
        return self.store.merge(cc,current,proofs,public=public,ids=only_ids)


def make_directory(store,owner,verify,cn,my,cidb,cream,vn):
    from dev_cidb import malaysia_directory,read_available
    from dev_cream import supplement

    def read(cc,*,only_ids=None,map_context=False,public=False):
        if cc=='cn':
            return cn.read(only_ids=only_ids) if cn.active() else []
        if cc=='vn':
            return vn.combined(vn.active(),vn.yellow.active(),not public and vn.provincial.active(),only_ids=only_ids)
        if cc=='my':
            if public:
                sites={key:{'website':entry['website']} for key,entry in (read_available(cream) or {}).items()
                       if entry.get('website')}
                rows=supplement(read_available(my) or [],sites)[0]
                return [row for row in rows if only_ids is None or row['enterprise_id'] in only_ids]
            return malaysia_directory(my,cidb,cream,map_context=map_context,only_ids=only_ids)['items']
        raise ValueError('scope_forbidden')
    return RegionalDirectory(store,owner,verify,read)


def sg_business(store,service,db,principal,row,evidence,view):
    """Keep admission IDs and current CRM/follow-up state. Never manufacture evidence."""
    from verdantrock_leads.lead_collection.sg_bca import DATASET_ID
    key=view['id']
    if (evidence and evidence.dataset_ids==[DATASET_ID] and evidence.identity_confirmed
            and not evidence.identity_conflict and not evidence.qualification_conflict
            and view['state'] in {'prospect','converted'} and view.get('profile_fields')):
        updated=max([row['created_at'],*(f['observed_at'] for f in view['profile_fields'])],key=time_value)
        proof=dict(source='sg_bca',revision=evidence.source_revision,first=row['created_at'],verified=updated)
        store.observe_sg(view,proof,evidence.uen)
    if evidence and (evidence.identity_conflict or evidence.qualification_conflict):return view
    # Read the display mask and CRM eligibility from the same snapshot.
    # The two purposes still have independent field restrictions.
    with store.connect() as archive:
        at=store.clock()
        current=store._read(archive,key,at,False)
        if not current and not archive.execute('SELECT 1 FROM facts WHERE key=? LIMIT 1',(key,)).fetchone():
            return view
        data=store._sg_fields(current)
        eligible=bool(data and store._read(archive,key,at,True))
    if not data:
        return dict(view,profile_fields=[],state='needs_recheck',name=None,crm_eligible=False,customer_id=None)
    # _view already resolved both fields for a current eligible lead. Only
    # do the second lookup when the archive restored an otherwise hidden row.
    linked=view.get('customer_id') if view.get('crm_eligible') else (
        service.crm_status(principal,key) if service.crm_status else None)
    if view.get('state') in ('prospect','converted'):
        last=dict(stage=view['follow_up_stage'],priority=view['follow_up_priority'])
    else:
        events=service._followup_rows(db,key)
        last=service._followup_current(events[0] if events else None)
    return dict(view,**data,state='converted' if linked else 'prospect',blocked_reason=None,
                customer_id=linked,crm_eligible=eligible,
                follow_up_stage=last['stage'],follow_up_priority=last['priority'])
