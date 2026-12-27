"""CRM application boundary. Identity, employee directory and source rights are injected ports."""
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import io
import json
import sqlite3
from uuid import UUID, uuid4

from .models import CustomerWrite, FollowupWrite, OpportunityWrite
from . import daily


def now(): return datetime.now(timezone.utc).isoformat()
def encoded(value): return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def page(rows,offset=0,limit=50):
    if not 0<=offset<=10000 or not 1<=limit<=100: raise ValueError('pagination_invalid')
    items=[];size=0
    for row in rows[offset:offset+limit]:
        row_size=len(encoded(row).encode('utf-8'))+1
        if size+row_size>384*1024:
            if not items:raise ValueError('response_scope_too_large')
            break
        items.append(row);size+=row_size
    consumed=offset+len(items)
    return dict(items=items,total=len(rows),next_offset=consumed if consumed<len(rows) else None,partial=False)

def projection_revision(projection):
    return hashlib.sha256(encoded(projection).encode()).hexdigest()


def field_digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def registration(value):
    return daily.canonical(value.get('registration_id'))


class CrmService:
    def __init__(self,repository,*,employee_directory=None,lead_projection=None,require_basis=False,
                 visible_links=None,check_independent=None):
        self.visible_links=visible_links
        self.check_independent=check_independent
        self.regional_preview=visible_links is not None
        self.repository=repository;self.employee_directory=employee_directory;self.lead_projection=lead_projection
        self.require_basis=require_basis

    @staticmethod
    def _role(actor,write=False):
        if actor.role not in ({'admin','sales'} if write else {'admin','sales','readonly'}):raise ValueError('crm_forbidden')

    def _country(self,actor,country):
        self._role(actor)
        if country not in actor.countries:raise ValueError('scope_forbidden')

    def employees(self,actor):
        self._role(actor)
        if self.employee_directory is None:raise ValueError('employee_directory_unavailable')
        result=[]
        for row in self.employee_directory(actor):
            value=row.get('value',row)
            # Only the administrator can assign a customer to a non-login label.
            assignable=value.get('role') in {'admin','sales'} or (
                actor.role=='admin' and value.get('role')=='assignee')
            if value.get('enabled') and assignable and set(value.get('countries',[]))&set(actor.countries):
                result.append(dict(id=row['id'],display_name=value.get('display_name',''),role=value['role'],countries=[c for c in value['countries'] if c in actor.countries]))
        if len(encoded(result).encode('utf-8'))>384*1024:raise ValueError('employee_directory_scope_too_large')
        return dict(items=result,total=len(result),next_offset=None,partial=False)

    def _owner(self,actor,owner,country):
        owner=str(owner)
        if actor.role!='admin' and owner!=actor.employee_id:raise ValueError('owner_forbidden')
        if not any(row['id']==owner and country in row['countries'] for row in self.employees(actor)['items']):raise ValueError('owner_invalid')
        return owner

    def _projection(self,actor,lead_id,purpose='crm',preview=False):
        if self.lead_projection is None:raise ValueError('source_projection_unavailable')
        result=self.lead_projection(str(lead_id),actor,require_crm=True,purpose=purpose)
        if not isinstance(result,dict):raise ValueError('source_projection_invalid')
        if result.get('country_code'):self._country(actor,result['country_code'])
        if ':' in lead_id and (lead_id[:2].upper()!=result.get('country_code') or
                result.get('eligible') and result.get('enterprise_id')!=lead_id):
            raise ValueError('identity_conflict')
        if not result.get('eligible'):
            if preview:return dict(result,prefills={},provenance={})
            raise ValueError('source_ineligible')
        return result

    def _owned(self,con,actor,row):
        """Check local CRM scope independently of the lead that supplied some fields."""
        self._role(actor)
        if row is None:raise ValueError('not_found')
        value=row['value'];self._country(actor,value['country_code'])
        if row['kind']=='customer' and value.get('recycled_at'):raise ValueError('not_found')
        if (value['country_code'] not in getattr(actor,'shared_countries',actor.countries)
                and row['kind'] not in {'customer','followup','lead_link'}):
            raise ValueError('scope_forbidden')
        if row['kind']=='lead_link':
            customer=self.repository.get(con,value['customer_id'])
            if not customer or customer['value'].get('recycled_at') or actor.role=='sales' and customer['value']['owner_id']!=actor.employee_id:raise ValueError('not_found')
            return row
        if actor.role=='sales' and value.get('owner_id')!=actor.employee_id:raise ValueError('not_found')
        return row

    def _display_projection(self,actor,lead_id):
        """Only a read may fall back to local facts. A failed lookup never grants use."""
        try:
            result = self._projection(actor,lead_id,preview=True)
            if result.get('eligible') is True and isinstance(result.get('prefills'),dict):
                return result, 'current'
            if result.get('eligible') is False:
                return result, 'restricted'
        except ValueError as error:
            if str(error) in {'source_rights_denied','source_ineligible','source_fields_denied','not_found'}:
                return {}, 'restricted'
            if str(error) not in {'source_projection_invalid','source_projection_unavailable'}:
                raise
        except (OSError,sqlite3.Error):
            pass
        return {}, 'unavailable'

    def _customer_view(self,actor,row):
        """Return a detached read model. Never persist the mask or reclassify a field."""
        value = row['value']
        source = value.get('provenance', {})
        if source.get('kind') != 'lead_projection':
            return row
        # Time-limited directory fields are resolved on read, never cached in CRM.
        if source.get('field_digests'):
            value = dict(value)
            row = dict(row,value=value)
        leads = source.get('lead_ids', [])
        fields = set(source.get('source_fields', []))
        transferable = {'name','registration_id','website','address','industry'}
        valid = bool(leads and 'name' in fields and fields <= transferable)
        hidden = set() if valid else transferable.copy()
        unavailable = not valid
        shared_master=bool(source.get('field_digests') and source.get('evidence',{}).get('kind')=='company_facts')
        independent = valid and (shared_master or bool(value.get('independent_basis')))
        for lead_id in leads:
            projection, status = self._display_projection(actor,lead_id)
            unavailable |= status == 'unavailable'
            if (status=='current' and source.get('field_digests') and
                    source.get('evidence',{}).get('admission')!=projection.get('provenance',{}).get('admission')):
                hidden.update(fields)
                independent=False
                continue
            if status != 'current':
                independent &= (projection.get('country_code') == value['country_code'] and
                                projection.get('blocked_reason') in {
                                    'source_not_available','crm_destination_rights_required',
                                    'lead_destination_rights_required','required_company_fields_missing'})
            elif (projection.get('country_code') != value['country_code'] or
                  source.get('enterprise_id') and projection.get('enterprise_id') != source['enterprise_id']):
                independent = False
            if (status != 'current' or projection.get('country_code') != value['country_code']
                    or source.get('enterprise_id') and projection.get('enterprise_id') != source['enterprise_id']):
                hidden.update(fields)
                continue
            allowed = projection.get('prefills', {})
            for key,digest in source.get('field_digests',{}).items():
                # A verified master can update referenced facts, never private CRM fields or a legal ID.
                live_field=shared_master and key in {'address','industry','website'} and (
                    projection.get('provenance',{}).get('kind')=='company_facts')
                if key in fields and key in allowed and (live_field or field_digest(allowed[key])==digest):
                    value[key]=allowed[key]
            hidden.update(key for key in fields if key not in allowed or allowed[key] != value.get(key))
            if any(key in fields and key in allowed and allowed[key]!=value.get(key)
                   for key in ('name','registration_id')):
                independent=False
        if not hidden:
            return row
        safe = dict(value,source_status='unavailable' if unavailable else 'restricted',
                    independent_writable=independent and not unavailable,
                    provenance={'kind':'lead_projection','source_fields':sorted(fields & transferable)})
        for key in hidden & transferable:
            safe[key] = '待核客户 · ' + row['id'][:8] if key == 'name' else ''
        return dict(row,value=safe)

    def _daily_account(self,con,actor,identity):
        row = self._owned(con,actor,self.repository.get(con,identity))
        if row['kind']!='customer':
            raise ValueError('not_found')
        view = self._customer_view(actor,row)
        if view['value'].get('source_status') and not view['value'].get('independent_writable'):
            raise ValueError('source_ineligible')
        return row, view

    def _access(self,con,actor,row,purpose='crm'):
        self._owned(con,actor,row)
        value=row['value']
        if row['kind'] in {'followup','opportunity'}:
            parent=self._owned(con,actor,self.repository.get(con,value['customer_id']))
            if parent['kind']!='customer' or parent['value']['country_code']!=value['country_code']:
                raise ValueError('not_found')
            # Child records contain independently entered CRM facts. Export still
            # needs the parent source's additional destination permission.
            if purpose=='export':
                self._access(con,actor,parent,purpose)
        if row['kind']=='customer' and (purpose=='display' or value.get('provenance',{}).get('field_digests')):
            view=self._customer_view(actor,row)
            if purpose=='display':return view
            if purpose!='crm' or view['value'].get('source_status'):raise ValueError('source_fields_denied')
            return view
        for lead_id in value.get('provenance',{}).get('lead_ids',[]):
            projection=self._projection(actor,lead_id,purpose)
            source_fields=value['provenance'].get('source_fields',[])
            fields=projection.get('prefills',{})
            if (projection.get('country_code')!=value['country_code'] or
                    any(key not in fields or value.get(key)!=fields[key] for key in source_fields)):
                raise ValueError('source_fields_denied')
            enterprise_id=value['provenance'].get('enterprise_id')
            if enterprise_id and enterprise_id!=projection.get('enterprise_id'):
                raise ValueError('source_fields_denied')
        return row

    def _get(self,con,actor,identity,kind,purpose='crm'):
        row=self._access(con,actor,self.repository.get(con,identity),purpose)
        if row['kind']!=kind:raise ValueError('not_found')
        return row

    def _new(self,kind,value,old=None):
        timestamp=now()
        return dict(id=old['id'] if old else str(uuid4()),kind=kind,revision=str(uuid4()),value=value,created_at=old['created_at'] if old else timestamp,updated_at=timestamp)

    def _save(self,con,actor,row,action):
        self.repository.save(con,row)
        con.execute('INSERT INTO crm_audit(actor,target,action,revision,at) VALUES(?,?,?,?,?)',(actor.employee_id,row['id'],action,row['revision'],now()))
        return row

    def _command(self,actor,key,action,body,work):
        self._role(actor,True);key=str(UUID(str(key)))
        digest=hashlib.sha256(encoded([action,body]).encode()).hexdigest()
        with self.repository.connect(True) as con:
            previous=con.execute('SELECT digest,result FROM crm_receipts WHERE actor=? AND operation_id=?',(actor.employee_id,key)).fetchone()
            if previous:
                if previous['digest']!=digest:raise ValueError('idempotency_conflict')
                result=self._read_receipt(con,actor,json.loads(previous['result']))
                return result
            result=work(con);result=dict(result,operation_id=key)
            stored=result
            if result.get('kind')=='customer':
                raw=self.repository.get(con,result['id'])
                if raw['value'].get('provenance',{}).get('field_digests'):
                    stored=dict(raw,operation_id=key)
            con.execute('INSERT INTO crm_receipts VALUES(?,?,?,?,?)',(actor.employee_id,key,digest,encoded(stored),now()))
            return result

    def _read_receipt(self,con,actor,result):
        if result.get('kind')=='customer_batch':
            if actor.role!='admin':raise ValueError('crm_forbidden')
            for identity in result['value']['ids']:
                row=self.repository.get(con,identity)
                if not row or row['kind']!='customer':raise ValueError('not_found')
                self._country(actor,row['value']['country_code'])
            return result
        if result.get('value',{}).get('provenance',{}).get('field_digests'):
            self._owned(con,actor,self.repository.get(con,result['id']))
            return self._customer_view(actor,result)
        self._receipt_access(con,actor,result)
        return result

    def _receipt_access(self,con,actor,result):
        row=self.repository.get(con,result['id'])
        if row and row['kind']=='customer' and result.get('value',{}).get('source_status'):
            self._owned(con,actor,row)
            current = self._customer_view(actor,row)['value']
            fields = row['value'].get('provenance',{}).get('source_fields',[])
            if any(result['value'].get(k)!=current.get(k) for k in fields):
                raise ValueError('source_fields_denied')
            return
        self._access(con,actor,row)
        # The command snapshot can contain an older source projection than the current record.
        stored=result.get('value',{})
        provenance=stored.get('provenance',{})
        for lead_id in provenance.get('lead_ids',[]):
            projection=self._projection(actor,lead_id)
            if any(key not in projection.get('prefills',{}) or stored.get(key)!=projection['prefills'][key]
                   for key in provenance.get('source_fields',[])):
                raise ValueError('source_fields_denied')
        if row['kind']=='lead_link':self._projection(actor,row['value']['lead_id'])
        if row['kind']=='export':self._export_access(con,actor,row)

    def operation(self,actor,key):
        self._role(actor)
        with self.repository.connect() as con:
            row=con.execute('SELECT result FROM crm_receipts WHERE actor=? AND operation_id=?',(actor.employee_id,str(key))).fetchone()
            if row is None:return None
            result=self._read_receipt(con,actor,json.loads(row['result']))
            return dict(operation_id=str(key),status='committed',result=result)

    @staticmethod
    def _revision(old,revision):
        if revision!=old['revision']:raise ValueError('revision_conflict')

    def write_customer(self,actor,key,body,identity=None,revision=None):
        value=body.model_dump(mode='json');self._country(actor,value['country_code']);self._owner(actor,value['owner_id'],value['country_code'])
        def work(con):
            old,view=self._daily_account(con,actor,identity) if identity else (None,None)
            incoming=dict(value)
            if self.require_basis and not incoming['independent_basis']:
                raise ValueError('independent_basis_required')
            if old:
                self._revision(old,revision)
                if old['value']['country_code']!=value['country_code']:raise ValueError('country_immutable')
                provenance=old['value'].get('provenance',{})
                # Only accept the visible representation; never replace a protected
                # value with its placeholder or let the client relabel it as manual.
                for field in provenance.get('source_fields',[]):
                    if incoming.get(field)!=view['value'].get(field):
                        raise ValueError('source_fields_denied')
                    incoming[field]=old['value'][field]
                # An independently supplied first ID may fill a blank. Changing an
                # established ID while the account is linked can change the legal entity.
                previous_id=daily.canonical(old['value'].get('registration_id'))
                if ((previous_id or not incoming['independent_basis']) and
                        daily.canonical(incoming['registration_id'])!=previous_id
                        and con.execute('SELECT 1 FROM crm_active_links WHERE customer_id=?',(old['id'],)).fetchone()):
                    raise ValueError('identity_conflict')
            customer=self._save(con,actor,self._customer(con,actor,incoming,old),'customer.update' if old else 'customer.create')
            if old and old['value']['owner_id']!=value['owner_id']:
                self._transfer_children(con,actor,{customer['id']},value['owner_id'])
            return self._customer_view(actor,customer)
        return self._command(actor,key,'customer.write',[identity,revision,value],work)

    def _transfer_children(self,con,actor,identities,owner):
        for kind in ('followup','opportunity','lead_link'):
            for child in self.repository.rows(con,kind):
                if child['value'].get('customer_id') not in identities:continue
                if kind=='lead_link' and not child['value']['active']:continue
                updated=self._new(kind,dict(child['value'],owner_id=owner),child)
                self._save(con,actor,updated,'owner.transfer')

    def customer_batch(self,actor,key,body):
        """Validate every target inside the same transaction. Never purge customer history."""
        if actor.role!='admin':raise ValueError('crm_forbidden')
        if not body.confirmed:raise ValueError('confirmation_required')
        if (body.action=='assign')!=(body.owner_id is not None):raise ValueError('invalid_input')
        if len({t.id for t in body.items})!=len(body.items):raise ValueError('invalid_input')
        def work(con):
            targets=[]
            markets=set()
            for target in body.items:
                row=self.repository.get(con,target.id)
                if not row or row['kind']!='customer':raise ValueError('not_found')
                value=row['value']
                self._country(actor,value['country_code'])
                self._revision(row,str(target.revision))
                if bool(value.get('recycled_at'))!=(body.action=='restore'):
                    raise ValueError('revision_conflict')
                if body.action=='assign':
                    self._daily_account(con,actor,row['id'])
                    markets.add(value['country_code'])
                targets.append(row)
            for country in markets:self._owner(actor,body.owner_id,country)
            changed=set()
            for old in targets:
                value=dict(old['value'])
                if body.action=='recycle':value['recycled_at']=now()
                elif body.action=='restore':value.pop('recycled_at')
                else:
                    if value['owner_id']==str(body.owner_id):continue
                    value['owner_id']=str(body.owner_id)
                self._save(con,actor,self._new('customer',value,old),'customer.'+body.action)
                changed.add(old['id'])
            if body.action=='assign' and changed:self._transfer_children(con,actor,changed,str(body.owner_id))
            return self._new('customer_batch',dict(action=body.action,count=len(changed),ids=[r['id'] for r in targets]))
        return self._command(actor,key,'customer.batch',body.model_dump(mode='json'),work)

    def recycle_bin(self,actor,*,country_code,offset=0,limit=50,text=''):
        if actor.role!='admin':raise ValueError('crm_forbidden')
        if country_code!='ALL':self._country(actor,country_code)
        rows=[]
        with self.repository.connect() as con:
            for row in self.repository.rows(con,'customer'):
                value=row['value']
                if not value.get('recycled_at') or value['country_code'] not in actor.countries:continue
                if country_code!='ALL' and country_code!=value['country_code']:continue
                current=self._customer_view(actor,row)
                if text and daily.canonical(text) not in daily.search_values(current['value']):continue
                # Only the minimum display fields are available until restored.
                rows.append(dict(current,value={k:current['value'].get(k) for k in
                    ('name','country_code','owner_id','recycled_at')}))
        rows.sort(key=lambda r:r['value']['recycled_at'],reverse=True)
        return page(rows,offset,limit)

    def _customer(self,con,actor,value,old=None,provenance=None):
        identifier=registration(value)
        name=daily.canonical(value['name'])
        check_name=not old or daily.canonical(old['value']['name'])!=name
        distinct=value.pop('different_entity_confirmed',False)
        review_name=False
        sites={s['id'] for s in value['sites']}
        for existing in self.repository.rows(con,'customer'):
            if old and existing['id']==old['id']:continue
            other=existing['value']
            if other['country_code']!=value['country_code']:continue
            other_id=registration(other)
            if other.get('provenance',{}).get('field_digests'):
                other_id=registration(self._customer_view(actor,existing)['value'])
            if identifier and identifier==other_id:
                if other.get('recycled_at') and actor.role=='admin':raise ValueError('customer_recycled')
                raise ValueError('duplicate_customer')
            if any(site['id'] in sites for site in other.get('sites',[])):
                raise ValueError('duplicate_site')
            if (check_name and not distinct and (value['independent_basis'] or provenance) and not (identifier and other_id)
                    and (actor.role!='sales' or other['owner_id']==actor.employee_id)
                    and daily.canonical(self._customer_view(actor,existing)['value']['name'])==name):
                review_name=True
        if review_name:raise ValueError('same_name_review')
        refs=set()
        if old and any(s['id'] not in sites for s in old['value'].get('sites',[])):
            refs={r['value']['site_id'] for r in self.repository.rows(con,'followup')
                  if r['value']['customer_id']==old['id'] and r['value'].get('site_id')}
        daily.validate_sections(value,old['value'] if old else None,refs)
        value=json.loads(encoded(value));known={c['id'] for c in old['value']['contacts']} if old else set();seen=set()
        for contact in value['contacts']:
            if contact['id'] and contact['id'] not in known:raise ValueError('contact_id_invalid')
            contact['id']=contact['id'] or str(uuid4())
            if contact['id'] in seen:raise ValueError('contact_id_duplicate')
            seen.add(contact['id'])
        value['provenance']=provenance or (old['value']['provenance'] if old else dict(kind='manual',lead_ids=[]))
        if provenance and provenance.get('field_digests'):
            for key in provenance['source_fields']:
                value[key]=''
        return self._new('customer',value,old)

    def get_customer(self,actor,identity):
        with self.repository.connect() as con:return self._get(con,actor,identity,'customer','display')

    def _list(self,actor,kind,*,country_code,offset=0,limit=50,text='',customer_id=None,industry=None,status=None,owner_id=None):
        all_markets=kind=='customer' and country_code=='ALL'
        if all_markets:
            self._role(actor)
            if not actor.countries:raise ValueError('scope_forbidden')
        else:self._country(actor,country_code)
        markets=set(actor.countries) if all_markets else {country_code}
        result=[]
        industries=set()
        with self.repository.connect() as con:
            for row in self.repository.rows(con,kind):
                value=row['value']
                if value['country_code'] not in markets or (actor.role=='sales' and value.get('owner_id')!=actor.employee_id):continue
                if customer_id and value.get('customer_id')!=str(customer_id):continue
                try:row=self._access(con,actor,row,'display')
                except ValueError as error:
                    if str(error)=='not_found':continue
                    raise
                value=row['value']
                if all_markets and value.get('industry'):industries.add(value['industry'])
                if status is not None and value.get('status')!=status:continue
                if owner_id is not None and value.get('owner_id')!=str(owner_id):continue
                if industry is not None and value.get('industry')!=industry:continue
                if text and daily.canonical(text) not in daily.search_values(value):continue
                result.append(row)
        result_page=page(result,offset,limit)
        if all_markets:result_page['industries']=sorted(industries)
        return result_page

    def customers(self,actor,**kwargs):return self._list(actor,'customer',**kwargs)
    def followups(self,actor,**kwargs):return self._list(actor,'followup',**kwargs)
    def opportunities(self,actor,**kwargs):return self._list(actor,'opportunity',**kwargs)

    def _activity(self,con,actor,value,*,previous=None):
        cid=value['customer_id']
        customer,_=self._daily_account(con,actor,cid)
        parent=customer['value']
        site=value.get('site_id')
        if site and not any(s['id']==site for s in parent.get('sites',[])):
            raise ValueError('site_not_found')
        owner=parent['owner_id']
        if value.get('owner_id') and value['owner_id']!=owner:
            raise ValueError('owner_customer_mismatch')
        self._owner(actor,owner,parent['country_code'])
        item=dict(value,country_code=parent['country_code'],owner_id=owner)
        if previous:
            item['supersedes']=previous['id']
        if item['status']=='planned':
            item['remind_at']=daily.reminder(item['due_at'],item.get('remind_at'))
        else:
            item['followed_at']=item.get('followed_at') or now()
            item['remind_at']=None
        if item.get('next_remind_at') and not item.get('next_due_at'):
            raise ValueError('next_plan_required')
        # Complete and schedule the successor under a single receipt and transaction.
        event=self._new('followup',item)
        successor=None
        if item['status']=='completed' and item.get('next_due_at'):
            if not item.get('next_plan'):
                raise ValueError('next_plan_required')
            successor=self._new('followup',dict(customer_id=cid,country_code=parent['country_code'],
                owner_id=owner,site_id=site,method=item['next_method'],content=item['next_plan'],
                due_at=item['next_due_at'],remind_at=daily.reminder(item['next_due_at'],item['next_remind_at']),
                status='planned',followed_at=None,result='',next_plan='',next_due_at=None,origin_id=event['id']))
            item['successor_id']=successor['id']
        self._save(con,actor,event,'followup.'+item.get('action','create'))
        if successor:
            self._save(con,actor,successor,'followup.create')
        return event

    def write_followup(self,actor,key,body):
        value=body.model_dump(mode='json')
        return self._command(actor,key,'followup.create',value,lambda con:self._activity(con,actor,value))

    def change_followup(self,actor,key,identity,revision,body):
        command=body.model_dump(mode='json')
        def work(con):
            old=self._get(con,actor,identity,'followup')
            self._revision(old,revision)
            # BEGIN IMMEDIATE serializes decisions. A stale client must never fork a plan.
            if con.execute("""SELECT 1 FROM crm_objects WHERE kind='followup'
                    AND json_extract(value,'$.supersedes')=? LIMIT 1""",(old['id'],)).fetchone():
                raise ValueError('revision_conflict')
            value=daily.updated_plan(old['value'],command,now())
            return self._activity(con,actor,value,previous=old)
        return self._command(actor,key,'followup.change',[str(identity),revision,command],work)

    def agenda(self,actor,*,country_code=None,customer_id=None,site_id=None,bucket='pending',
               offset=0,limit=50,at=None):
        """Evaluate the whole authorized set before filtering or paginating, including on restart."""
        self._role(actor)
        if country_code:
            self._country(actor,country_code)
        counts=dict(pending=0,today=0,upcoming=0,overdue=0,due=0)
        if bucket not in {*counts,'history'}:
            raise ValueError('invalid_bucket')
        at=at or datetime.now(timezone.utc)
        with self.repository.connect() as con:
            rows=self.repository.rows(con,'followup')
            superseded={r['value']['supersedes'] for r in rows if 'supersedes' in r['value']}
            parents={}
            matches=[]
            for row in rows:
                v=row['value']
                cid=v['customer_id']
                if (v['country_code'] not in actor.countries or country_code and country_code!=v['country_code']
                        or customer_id and str(customer_id)!=cid or site_id and str(site_id)!=v.get('site_id')
                        or actor.role=='sales' and v['owner_id']!=actor.employee_id):
                    continue
                if cid not in parents:
                    parent=self.repository.get(con,cid)
                    if not parent or parent['kind']!='customer' or parent['value']['country_code']!=v['country_code']:
                        raise ValueError('customer_record_unavailable')
                    if parent['value'].get('recycled_at'):continue
                    if actor.role=='sales' and parent['value']['owner_id']!=actor.employee_id:
                        continue
                    parents[cid]=self._owned(con,actor,parent)
                current=row['id'] not in superseded
                tags=daily.buckets(v,at) if current and v['status']=='planned' else []
                for tag in tags:
                    counts[tag]+=1
                if bucket=='history' or bucket in tags:
                    matches.append(dict(row,is_current=current,reminder_flags=tags))
            if bucket=='history':
                matches.reverse()
            else:
                matches.sort(key=lambda r:(daily.instant(r['value']['due_at']),r['id']))
            # Only resolve display fields for this page. They never enter the stored events.
            names={}
            page_rows=[]
            for row in matches[offset:offset+limit]:
                v=row['value']
                cid=v['customer_id']
                if cid not in names:
                    names[cid]=self._customer_view(actor,parents[cid])['value']
                parent=names[cid]
                site=next((s for s in parent.get('sites',[]) if s['id']==v.get('site_id')),None)
                page_rows.append(dict(row,customer_name=parent['name'],site_name=site['name'] if site else None,
                    can_change=not parent.get('source_status') or bool(parent.get('independent_writable'))))
            result=page(page_rows,limit=limit)
            following=offset+len(result['items'])
            return dict(result,total=len(matches),counts=counts,
                        next_offset=following if following<len(matches) else None,as_of=at.isoformat())

    def get_opportunity(self,actor,identity):
        with self.repository.connect() as con:return self._get(con,actor,identity,'opportunity')

    def write_opportunity(self,actor,key,body,identity=None,revision=None):
        value=body.model_dump(mode='json');value['amount']=format(Decimal(value['amount']),'.2f')
        def work(con):
            customer=self._get(con,actor,value['customer_id'],'customer');old=self._get(con,actor,identity,'opportunity') if identity else None
            if old:
                self._revision(old,revision)
                if old['value']['customer_id']!=value['customer_id']:raise ValueError('customer_immutable')
                if old['value']['stage'] in {'won','lost'} and old['value']['stage']!=value['stage']:raise ValueError('terminal_stage')
            if value['stage'] in {'won','lost'} and not value['close_reason']:raise ValueError('close_reason_required')
            v=dict(value,country_code=customer['value']['country_code'],owner_id=value.get('owner_id') or customer['value']['owner_id'])
            if v['owner_id']!=customer['value']['owner_id']:raise ValueError('owner_customer_mismatch')
            self._owner(actor,v['owner_id'],v['country_code'])
            return self._save(con,actor,self._new('opportunity',v,old),'opportunity.update' if old else 'opportunity.create')
        return self._command(actor,key,'opportunity.write',[identity,revision,value],work)

    def history(self,actor,identity,offset=0,limit=50):
        with self.repository.connect() as con:
            self._access(con,actor,self.repository.get(con,identity),'display')
            rows=[dict(row) for row in con.execute('SELECT * FROM crm_audit WHERE target=? ORDER BY id DESC',(str(identity),))]
        return page(rows,offset,limit)

    def stats(self,actor,country_code):
        self._country(actor,country_code);amounts={};stages={};counts={};classifications={};owners={};stage_amounts={}
        today = datetime.now().astimezone().date()
        days = {(today-timedelta(days=n)).isoformat():0 for n in reversed(range(30))}
        dates_known = True
        statuses = dict(prospect=0,active=0,inactive=0)
        with self.repository.connect() as con:
            for kind in ['customer','followup','opportunity']:
                if kind=='opportunity' and country_code not in getattr(actor,'shared_countries',actor.countries):
                    counts['opportunities']=None
                    stages['won']=None
                    continue
                count=0
                for row in self.repository.rows(con,kind):
                    v=row['value']
                    if v['country_code']!=country_code or (actor.role=='sales' and v['owner_id']!=actor.employee_id):continue
                    try:v=self._access(con,actor,row,'display')['value']
                    except ValueError as error:
                        if str(error)=='not_found':continue
                        raise
                    count+=1
                    if kind=='customer':
                        statuses[v['status']] += 1
                        try:
                            created = datetime.fromisoformat(row['created_at'])
                            if created.tzinfo is None or created.astimezone().date() > today:
                                dates_known = False
                            date = created.astimezone().date().isoformat()
                            if date in days:
                                days[date] += 1
                        except (TypeError, ValueError, OverflowError, OSError):
                            dates_known = False
                        classification=v.get('industry') or ('资料待核' if v.get('source_status') else 'Unclassified')
                        classifications[classification]=classifications.get(classification,0)+1;owners[v['owner_id']]=owners.get(v['owner_id'],0)+1
                    if kind=='opportunity':
                        amounts[v['currency']]=amounts.get(v['currency'],Decimal('0'))+Decimal(v['amount']);stages[v['stage']]=stages.get(v['stage'],0)+1
                        bucket=stage_amounts.setdefault(v['stage'],{});bucket[v['currency']]=bucket.get(v['currency'],Decimal('0'))+Decimal(v['amount'])
                counts['opportunities' if kind=='opportunity' else kind+'s']=count
        # Only a completed, access-filtered scan can establish a zero won count.
        stages.setdefault('won', 0)
        counts['status_counts'] = statuses
        counts['customer_days'] = [dict(date=date,count=count) for date,count in days.items()] if dates_known else None
        return dict(counts,classification_counts=classifications,owner_counts=owners,stage_amounts_by_currency={stage:{currency:format(amount,'.2f') for currency,amount in bucket.items()} for stage,bucket in stage_amounts.items()},amounts_by_currency={key:format(value,'.2f') for key,value in amounts.items()},stages=stages)

    def active_links(self,actor):
        """Only local pointers. The caller intersects them with currently visible directory rows."""
        self._role(actor)
        with self.repository.connect() as con:
            items={}
            for pair in con.execute('SELECT * FROM crm_active_links'):
                row=self.repository.get(con,pair['link_id'])
                try:self._owned(con,actor,row)
                except ValueError as e:
                    if str(e) in {'scope_forbidden','not_found'}:continue
                    raise
                v=row['value']
                if (not v['active'] or pair['lead_id']!=v['lead_id'] or pair['customer_id']!=v['customer_id']):
                    raise ValueError('link_index_unavailable')
                items[v['lead_id']]=v['customer_id']
        if items and self.visible_links:
            visible=self.visible_links(actor,items)
            items={k:v for k,v in items.items() if k in visible}
        return dict(items=items)

    def preview_link(self,actor,body):
        self._role(actor);lead_id=str(body.lead_id);projection=self._projection(actor,lead_id,preview=True)
        prefills=projection.get('prefills',{}) if projection.get('eligible') else {};reliable=[];names=[]
        enterprise_id = projection.get('enterprise_id') if projection.get('eligible') else None
        source_id = registration(prefills)
        with self.repository.connect() as con:
            for row in self.repository.rows(con,'customer'):
                if row['value']['country_code'] not in actor.countries or (actor.role=='sales' and row['value']['owner_id']!=actor.employee_id):continue
                if not projection.get('eligible') or row['value']['country_code']!=projection.get('country_code'):continue
                try:v=self._access(con,actor,row)['value']
                except ValueError:continue
                item=dict(id=row['id'],name=v['name'],revision=row['revision'])
                target_id = registration(v)
                target_enterprise = v.get('provenance',{}).get('enterprise_id')
                exact_identity = (source_id == target_id if source_id else bool(enterprise_id and target_enterprise == enterprise_id))
                if (exact_identity and (not enterprise_id or target_enterprise in {None, enterprise_id})
                        and v['country_code']==projection.get('country_code')):
                    reliable.append(item)
                elif prefills.get('name') and daily.canonical(v['name'])==daily.canonical(prefills['name']):names.append(item)
            active=con.execute('SELECT link_id FROM crm_active_links WHERE lead_id=?',(lead_id,)).fetchone()
            current=None
            if active:
                row=self.repository.get(con,active['link_id'])
                if actor.role=='admin' and row and row['value']['country_code'] in actor.countries:
                    parent=self.repository.get(con,row['value']['customer_id'])
                    if parent and parent['value'].get('recycled_at'):raise ValueError('customer_recycled')
                try:self._access(con,actor,row);current=row
                except ValueError:pass
        return dict(country_code=projection.get('country_code'), eligible=bool(projection.get('eligible')),
                    blocked_reasons=projection.get('blocked_reasons') or ([projection['blocked_reason']] if projection.get('blocked_reason') else []),
                    permitted_prefills=prefills,provenance=projection.get('provenance',{}),
                    field_basis={field:projection.get('field_basis',{}).get(field) or
                                 ('已核准的字段证据' if field in projection.get('provenance',{}).get('profile_reviews',{})
                                  else '已核准的登记资料') for field in prefills},
                    duplicate_candidates=dict(reliable_identifier=reliable[:50],name_only=names[:50],partial=len(reliable)>50 or len(names)>50),
                    company_record=projection.get('provenance',{}).get('kind')=='company_facts',
                    preview_revision=projection_revision(projection),
                    current_link=current)

    def link(self,actor,key,body):
        value=body.model_dump(mode='json')
        def work(con):
            if not value['confirmed']:raise ValueError('confirmation_required')
            projection=self._projection(actor,value['lead_id']);country=projection['country_code']
            if con.execute('SELECT 1 FROM crm_active_links WHERE lead_id=?',(value['lead_id'],)).fetchone():raise ValueError('lead_already_linked')
            if (value['preview_revision'] or projection.get('reference_only')) and (
                    value['preview_revision']!=projection_revision(projection)):
                raise ValueError('revision_conflict')
            enterprise_id=projection.get('enterprise_id')
            known_enterprise=next((row for row in self.repository.rows(con,'customer') if enterprise_id and
                                  row['value'].get('provenance',{}).get('enterprise_id')==enterprise_id),None)
            if self.check_independent and ':' in value['lead_id']:
                self.check_independent(value['lead_id'],dict(value['supplement'] or {},reason=value['reason']))
            if value['customer_id']:
                if value['supplement']:raise ValueError('invalid_input')
                customer=self._get(con,actor,value['customer_id'],'customer')
                if customer['value']['country_code']!=country:raise ValueError('link_country_mismatch')
                target_enterprise=customer['value'].get('provenance',{}).get('enterprise_id')
                if enterprise_id and (target_enterprise not in {None,enterprise_id} or
                                      known_enterprise and known_enterprise['id']!=customer['id']):
                    raise ValueError('identity_conflict')
                source_id=registration(projection.get('prefills',{}))
                target_id=registration(customer['value'])
                if enterprise_id and (source_id != target_id if source_id else target_enterprise != enterprise_id):
                    raise ValueError('identity_conflict')
                if source_id:
                    if target_id and target_id!=source_id:raise ValueError('identity_conflict')
                    for candidate in self.repository.rows(con,'customer'):
                        v=candidate['value']
                        if candidate['id']!=customer['id'] and v['country_code']==country and registration(self._customer_view(actor,candidate)['value'])==source_id:
                            raise ValueError('identity_conflict')
            else:
                if known_enterprise:raise ValueError('duplicate_customer')
                owner=self._owner(actor,value['owner_id'] or actor.employee_id,country)
                prefills={key:item for key,item in projection.get('prefills',{}).items() if key in {'name','registration_id','website','address','industry'}}
                extra={k:v for k,v in (value['supplement'] or {}).items() if v}
                if set(extra)&set(prefills):raise ValueError('source_fields_denied')
                dto=CustomerWrite(**prefills,**extra,country_code=country,owner_id=owner,
                                  different_entity_confirmed=value['different_entity_confirmed'])
                provenance=dict(kind='lead_projection',lead_ids=[value['lead_id']],source_fields=list(prefills),evidence=projection.get('provenance',{}))
                if enterprise_id:provenance['enterprise_id']=enterprise_id
                if projection.get('reference_only'):
                    provenance['field_digests']={k:field_digest(v) for k,v in prefills.items()}
                customer=self._customer(con,actor,dto.model_dump(mode='json'),provenance=provenance)
                self._save(con,actor,customer,'customer.convert')
            v=dict(lead_id=value['lead_id'],customer_id=customer['id'],country_code=country,owner_id=customer['value']['owner_id'],active=True,reason=value['reason'])
            if enterprise_id:v['enterprise_id']=enterprise_id
            if value.get('preview_revision'):v['preview_revision']=value['preview_revision']
            if projection.get('reference_only'):
                v['admission']=projection.get('provenance',{}).get('admission')
            row=self._new('lead_link',v);self._save(con,actor,row,'lead_link.create')
            con.execute('INSERT INTO crm_active_links VALUES(?,?,?)',(value['lead_id'],row['id'],customer['id']))
            return row
        return self._command(actor,key,'lead_link.create',value,work)

    def active_lead_customer(self,actor,lead_id):
        """Read authoritative conversion state without a second cross-store write."""
        self._role(actor)
        with self.repository.connect() as con:
            link=con.execute('SELECT customer_id FROM crm_active_links WHERE lead_id=?',(lead_id,)).fetchone()
            if link is None:return None
            try:self._owned(con,actor,self.repository.get(con,link['customer_id']))
            except ValueError as error:
                if str(error) not in {'not_found','scope_forbidden'}:raise
                return None
            return link['customer_id']

    def links(self,actor,*,lead_id=None,customer_id=None,offset=0,limit=50):
        self._role(actor)
        if not lead_id and not customer_id:raise ValueError('link_filter_required')
        with self.repository.connect() as con:
            rows=[]
            for row in self.repository.rows(con,'lead_link'):
                value=row['value']
                if lead_id and value['lead_id']!=str(lead_id) or customer_id and value['customer_id']!=str(customer_id):continue
                customer=self.repository.get(con,value['customer_id'])
                if value['country_code'] not in actor.countries or not customer or customer['value'].get('recycled_at') or actor.role=='sales' and customer['value']['owner_id']!=actor.employee_id:continue
                # Link metadata is system-owned and contains no provider fields.
                p,status=self._display_projection(actor,value['lead_id'])
                if status=='current' and (p.get('country_code')!=value['country_code'] or
                        value.get('admission')!=p.get('provenance',{}).get('admission') or
                        value.get('enterprise_id') and p.get('enterprise_id')!=value['enterprise_id']):
                    status='restricted'
                contact=p.get('business_fields',{}) if status=='current' and value['active'] else {}
                rows.append(dict(row,value=dict(value,owner_id=customer['value']['owner_id'],business_fields=contact,
                    customer_status=customer['value']['status'],current_eligible=status=='current',
                    directory_visible=status=='current' and p.get('directory_visible') is True,
                    source_status=status,
                    blocked_reasons=p.get('blocked_reasons') or ([p['blocked_reason']] if p.get('blocked_reason') else []),
                    current_provenance=p.get('provenance',{}) if status=='current' else {})))
            return page(rows,offset,limit)

    def unlink(self,actor,key,identity,revision,body):
        value=body.model_dump(mode='json')
        def work(con):
            old=self._get(con,actor,identity,'lead_link');self._revision(old,revision)
            if not old['value']['active']:raise ValueError('link_inactive')
            row=self._new('lead_link',dict(old['value'],active=False,unlink_reason=value['reason']),old)
            con.execute('DELETE FROM crm_active_links WHERE link_id=?',(identity,))
            return self._save(con,actor,row,'lead_link.unlink')
        return self._command(actor,key,'lead_link.unlink',[identity,revision,value],work)

    def _export_access(self,con,actor,row):
        self._access(con,actor,row)
        if row['value']['requested_by']!=actor.employee_id:raise ValueError('not_found')
        for identity in row['value']['record_ids']:
            current=self._access(con,actor,self.repository.get(con,identity),'export')
            if current['kind'] not in {'customer','followup','opportunity'}:raise ValueError('not_found')
        return row

    @staticmethod
    def _public_export(row):return dict(row,value={key:value for key,value in row['value'].items() if key!='csv_content'})

    def create_export(self,actor,key,body):
        value=body.model_dump(mode='json');self._country(actor,value['country_code'])
        def work(con):
            kind={'customers':'customer','followups':'followup','opportunities':'opportunity'}[value['kind']]
            rows=[]
            for row in self.repository.rows(con,kind):
                v=row['value']
                if v['country_code']!=value['country_code'] or (actor.role=='sales' and v['owner_id']!=actor.employee_id):continue
                if value['customer_id'] and (row['id'] if kind=='customer' else v.get('customer_id'))!=value['customer_id']:continue
                parent=row if kind=='customer' else self.repository.get(con,v['customer_id'])
                if parent and parent['value'].get('recycled_at'):continue
                self._access(con,actor,row,'export');rows.append(row)
            if len(rows)>value['limit']:raise ValueError('export_scope_too_large')
            fields={'customer':['name','country_code','registration_id','website','address','industry','status','owner_id'], 'followup':['customer_id','content','due_at','status','owner_id'], 'opportunity':['customer_id','title','amount','currency','stage','close_reason','owner_id']}[kind]
            out=io.StringIO(newline='');writer=csv.writer(out);writer.writerow(['id']+fields)
            def cell(item):
                text=str(item or '')
                return "'"+text if text.lstrip().startswith(('=','+','-','@','\t','\r','\n')) else text
            for row in rows:writer.writerow([row['id']]+[cell(row['value'].get(field,'')) for field in fields])
            content=out.getvalue()
            if len(content.encode('utf-8-sig'))>524288:raise ValueError('export_scope_too_large')
            v=dict(value,owner_id=actor.employee_id,requested_by=actor.employee_id,row_count=len(rows),record_ids=[row['id'] for row in rows],csv_content=content,sha256=hashlib.sha256(content.encode('utf-8-sig')).hexdigest(),status='completed')
            row=self._save(con,actor,self._new('export',v),'export.create')
            return self._public_export(row)
        return self._command(actor,key,'export.create',value,work)

    def exports(self,actor,*,country_code,offset=0,limit=50):
        self._country(actor,country_code)
        with self.repository.connect() as con:
            rows=[self._public_export(self._export_access(con,actor,row)) for row in self.repository.rows(con,'export') if row['value']['country_code']==country_code and row['value']['requested_by']==actor.employee_id]
            return page(rows,offset,limit)

    def get_export(self,actor,identity):
        with self.repository.connect() as con:
            row=self._get(con,actor,identity,'export');return self._public_export(self._export_access(con,actor,row))

    def download_export(self,actor,identity,key=None):
        self._role(actor,True)
        with self.repository.connect(True) as con:
            row=self._get(con,actor,identity,'export');self._export_access(con,actor,row)
            operation=str(UUID(str(key))) if key else str(uuid4());result=dict(self._public_export(row),operation_id=operation)
            digest='download:'+str(identity)
            previous=con.execute('SELECT digest FROM crm_receipts WHERE actor=? AND operation_id=?',(actor.employee_id,operation)).fetchone()
            if previous:
                if previous['digest']!=digest:raise ValueError('idempotency_conflict')
                return row['value']['csv_content'].encode('utf-8-sig')
            con.execute('INSERT INTO crm_audit(actor,target,action,revision,at) VALUES(?,?,?,?,?)',(actor.employee_id,row['id'],'export.download',row['revision'],now()))
            con.execute('INSERT INTO crm_receipts VALUES(?,?,?,?,?)',(actor.employee_id,operation,digest,encoded(result),now()))
            return row['value']['csv_content'].encode('utf-8-sig')
