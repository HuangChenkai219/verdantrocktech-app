"""CRM application boundary. Identity, employee directory and source rights are injected ports."""
import csv
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import io
import json
from uuid import UUID, uuid4

from .models import CustomerWrite, FollowupWrite, OpportunityWrite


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

class CrmService:
    def __init__(self,repository,*,employee_directory=None,lead_projection=None):
        self.repository=repository;self.employee_directory=employee_directory;self.lead_projection=lead_projection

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
            if value.get('enabled') and value.get('role') in {'admin','sales'} and set(value.get('countries',[]))&set(actor.countries):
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
        if not result.get('eligible'):
            if preview:return dict(result,prefills={},provenance={})
            raise ValueError('source_ineligible')
        return result

    def _access(self,con,actor,row,purpose='crm'):
        self._role(actor)
        if row is None:raise ValueError('not_found')
        value=row['value'];self._country(actor,value['country_code'])
        if row['kind']=='lead_link':
            customer=self.repository.get(con,value['customer_id'])
            if not customer or actor.role=='sales' and customer['value']['owner_id']!=actor.employee_id:raise ValueError('not_found')
            return row
        if actor.role=='sales' and value.get('owner_id')!=actor.employee_id:raise ValueError('not_found')
        if row['kind'] in {'followup','opportunity'}:
            self._access(con,actor,self.repository.get(con,value['customer_id']),purpose)
        for lead_id in value.get('provenance',{}).get('lead_ids',[]):
            projection=self._projection(actor,lead_id,purpose)
            source_fields=value['provenance'].get('source_fields',[])
            fields=projection.get('prefills',{})
            if set(source_fields)-set(fields):raise ValueError('source_fields_denied')
            enterprise_id=value['provenance'].get('enterprise_id')
            if enterprise_id and (enterprise_id!=projection.get('enterprise_id') or
                                  any(value.get(key)!=fields[key] for key in source_fields)):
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
                result=json.loads(previous['result']);self._receipt_access(con,actor,result)
                return result
            result=work(con);result=dict(result,operation_id=key)
            con.execute('INSERT INTO crm_receipts VALUES(?,?,?,?,?)',(actor.employee_id,key,digest,encoded(result),now()))
            return result

    def _receipt_access(self,con,actor,result):
        row=self.repository.get(con,result['id'])
        self._access(con,actor,row)
        # The command snapshot can contain an older source projection than the current record.
        stored=result.get('value',{})
        provenance=stored.get('provenance',{})
        for lead_id in provenance.get('lead_ids',[]):
            projection=self._projection(actor,lead_id)
            if provenance.get('enterprise_id') and any(stored.get(key)!=projection.get('prefills',{}).get(key)
                    for key in provenance.get('source_fields',[])):
                raise ValueError('source_fields_denied')
        if row['kind']=='lead_link':self._projection(actor,row['value']['lead_id'])
        if row['kind']=='export':self._export_access(con,actor,row)

    def operation(self,actor,key):
        self._role(actor)
        with self.repository.connect() as con:
            row=con.execute('SELECT result FROM crm_receipts WHERE actor=? AND operation_id=?',(actor.employee_id,str(key))).fetchone()
            if row is None:return None
            result=json.loads(row['result']);self._receipt_access(con,actor,result)
            return dict(operation_id=str(key),status='committed',result=result)

    @staticmethod
    def _revision(old,revision):
        if revision!=old['revision']:raise ValueError('revision_conflict')

    def write_customer(self,actor,key,body,identity=None,revision=None):
        value=body.model_dump(mode='json');self._country(actor,value['country_code']);self._owner(actor,value['owner_id'],value['country_code'])
        def work(con):
            old=self._get(con,actor,identity,'customer') if identity else None
            if old:
                self._revision(old,revision)
                if old['value']['country_code']!=value['country_code']:raise ValueError('country_immutable')
                provenance=old['value'].get('provenance',{})
                if provenance.get('enterprise_id') and any(value.get(key)!=old['value'].get(key)
                        for key in provenance.get('source_fields',[])):
                    raise ValueError('source_fields_denied')
            customer=self._save(con,actor,self._customer(con,actor,value,old),'customer.update' if old else 'customer.create')
            if old and old['value']['owner_id']!=value['owner_id']:
                for kind in ['followup','opportunity','lead_link']:
                    for child in self.repository.rows(con,kind):
                        if child['value'].get('customer_id')!=customer['id']:continue
                        if kind=='lead_link' and not child['value']['active']:continue
                        updated=self._new(kind,dict(child['value'],owner_id=value['owner_id']),child)
                        self._save(con,actor,updated,'owner.transfer')
            return customer
        return self._command(actor,key,'customer.write',[identity,revision,value],work)

    def _customer(self,con,actor,value,old=None,provenance=None):
        identifier=value.get('registration_id','').strip().casefold()
        if identifier:
            for existing in self.repository.rows(con,'customer'):
                if old and existing['id']==old['id']:continue
                other=existing['value']
                if other['country_code']==value['country_code'] and other.get('registration_id','').strip().casefold()==identifier:
                    raise ValueError('duplicate_customer')
        value=json.loads(encoded(value));known={c['id'] for c in old['value']['contacts']} if old else set();seen=set()
        for contact in value['contacts']:
            if contact['id'] and contact['id'] not in known:raise ValueError('contact_id_invalid')
            contact['id']=contact['id'] or str(uuid4())
            if contact['id'] in seen:raise ValueError('contact_id_duplicate')
            seen.add(contact['id'])
        value['provenance']=provenance or (old['value']['provenance'] if old else dict(kind='manual',lead_ids=[]))
        return self._new('customer',value,old)

    def get_customer(self,actor,identity):
        with self.repository.connect() as con:return self._get(con,actor,identity,'customer')

    def _list(self,actor,kind,*,country_code,offset=0,limit=50,text='',customer_id=None,industry=None,status=None,owner_id=None):
        self._country(actor,country_code);result=[]
        with self.repository.connect() as con:
            for row in self.repository.rows(con,kind):
                value=row['value']
                if value['country_code']!=country_code or (actor.role=='sales' and value.get('owner_id')!=actor.employee_id):continue
                if customer_id and value.get('customer_id')!=str(customer_id):continue
                if industry is not None and value.get('industry')!=industry:continue
                if status is not None and value.get('status')!=status:continue
                if owner_id is not None and value.get('owner_id')!=str(owner_id):continue
                if text and text.casefold() not in (value.get('name','')+' '+value.get('registration_id','')).casefold():continue
                try:self._access(con,actor,row)
                except ValueError as error:
                    if str(error)=='not_found' or (value.get('provenance',{}).get('enterprise_id') and
                                                  str(error) in {'source_ineligible','source_fields_denied'}):continue
                    raise
                result.append(row)
        return page(result,offset,limit)

    def customers(self,actor,**kwargs):return self._list(actor,'customer',**kwargs)
    def followups(self,actor,**kwargs):return self._list(actor,'followup',**kwargs)
    def opportunities(self,actor,**kwargs):return self._list(actor,'opportunity',**kwargs)

    def write_followup(self,actor,key,body):
        value=body.model_dump(mode='json')
        def work(con):
            customer=self._get(con,actor,value['customer_id'],'customer');v=dict(value,country_code=customer['value']['country_code'],owner_id=value.get('owner_id') or customer['value']['owner_id'],followed_at=value.get('followed_at') or now())
            if v['owner_id']!=customer['value']['owner_id']:raise ValueError('owner_customer_mismatch')
            self._owner(actor,v['owner_id'],v['country_code'])
            return self._save(con,actor,self._new('followup',v),'followup.create')
        return self._command(actor,key,'followup.create',value,work)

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
            self._access(con,actor,self.repository.get(con,identity))
            rows=[dict(row) for row in con.execute('SELECT * FROM crm_audit WHERE target=? ORDER BY id DESC',(str(identity),))]
        return page(rows,offset,limit)

    def stats(self,actor,country_code):
        self._country(actor,country_code);amounts={};stages={};counts={};classifications={};owners={};stage_amounts={}
        with self.repository.connect() as con:
            for kind in ['customer','followup','opportunity']:
                count=0
                for row in self.repository.rows(con,kind):
                    v=row['value']
                    if v['country_code']!=country_code or (actor.role=='sales' and v['owner_id']!=actor.employee_id):continue
                    try:self._access(con,actor,row)
                    except ValueError as error:
                        if str(error)=='not_found':continue
                        raise
                    count+=1
                    if kind=='customer':
                        classification=v.get('industry') or 'Unclassified'
                        classifications[classification]=classifications.get(classification,0)+1;owners[v['owner_id']]=owners.get(v['owner_id'],0)+1
                    if kind=='opportunity':
                        amounts[v['currency']]=amounts.get(v['currency'],Decimal('0'))+Decimal(v['amount']);stages[v['stage']]=stages.get(v['stage'],0)+1
                        bucket=stage_amounts.setdefault(v['stage'],{});bucket[v['currency']]=bucket.get(v['currency'],Decimal('0'))+Decimal(v['amount'])
                counts['opportunities' if kind=='opportunity' else kind+'s']=count
        # Only a completed, access-filtered scan can establish a zero won count.
        stages.setdefault('won', 0)
        return dict(counts,classification_counts=classifications,owner_counts=owners,stage_amounts_by_currency={stage:{currency:format(amount,'.2f') for currency,amount in bucket.items()} for stage,bucket in stage_amounts.items()},amounts_by_currency={key:format(value,'.2f') for key,value in amounts.items()},stages=stages)

    def preview_link(self,actor,body):
        self._role(actor);lead_id=str(body.lead_id);projection=self._projection(actor,lead_id,preview=True)
        prefills=projection.get('prefills',{}) if projection.get('eligible') else {};reliable=[];names=[]
        enterprise_id = projection.get('enterprise_id') if projection.get('eligible') else None
        source_id = (prefills.get('registration_id') or '').strip().casefold()
        with self.repository.connect() as con:
            for row in self.repository.rows(con,'customer'):
                if row['value']['country_code'] not in actor.countries or (actor.role=='sales' and row['value']['owner_id']!=actor.employee_id):continue
                try:self._access(con,actor,row)
                except ValueError:continue
                v=row['value'];item=dict(id=row['id'],name=v['name'],revision=row['revision'])
                target_id = v.get('registration_id','').strip().casefold()
                target_enterprise = v.get('provenance',{}).get('enterprise_id')
                exact_identity = (source_id == target_id if source_id else bool(enterprise_id and target_enterprise == enterprise_id))
                if (exact_identity and (not enterprise_id or target_enterprise in {None, enterprise_id})
                        and v['country_code']==projection.get('country_code')):
                    reliable.append(item)
                elif prefills.get('name') and v['name'].casefold()==prefills['name'].casefold():names.append(item)
            active=con.execute('SELECT link_id FROM crm_active_links WHERE lead_id=?',(lead_id,)).fetchone()
            current=None
            if active:
                row=self.repository.get(con,active['link_id'])
                try:self._access(con,actor,row);current=row
                except ValueError:pass
        return dict(eligible=bool(projection.get('eligible')),blocked_reasons=projection.get('blocked_reasons') or ([projection['blocked_reason']] if projection.get('blocked_reason') else []),permitted_prefills=prefills,provenance=projection.get('provenance',{}),duplicate_candidates=dict(reliable_identifier=reliable[:50],name_only=names[:50],partial=len(reliable)>50 or len(names)>50),current_link=current)

    def link(self,actor,key,body):
        value=body.model_dump(mode='json')
        def work(con):
            if not value['confirmed']:raise ValueError('confirmation_required')
            projection=self._projection(actor,value['lead_id']);country=projection['country_code']
            if con.execute('SELECT 1 FROM crm_active_links WHERE lead_id=?',(value['lead_id'],)).fetchone():raise ValueError('lead_already_linked')
            enterprise_id=projection.get('enterprise_id')
            known_enterprise=next((row for row in self.repository.rows(con,'customer') if enterprise_id and
                                  row['value'].get('provenance',{}).get('enterprise_id')==enterprise_id),None)
            if value['customer_id']:
                customer=self._get(con,actor,value['customer_id'],'customer')
                if customer['value']['country_code']!=country:raise ValueError('link_country_mismatch')
                target_enterprise=customer['value'].get('provenance',{}).get('enterprise_id')
                if enterprise_id and (target_enterprise not in {None,enterprise_id} or
                                      known_enterprise and known_enterprise['id']!=customer['id']):
                    raise ValueError('identity_conflict')
                source_id=str(projection.get('prefills',{}).get('registration_id') or '').strip().casefold()
                target_id=customer['value'].get('registration_id','').strip().casefold()
                if enterprise_id and (source_id != target_id if source_id else target_enterprise != enterprise_id):
                    raise ValueError('identity_conflict')
                if source_id:
                    if target_id and target_id!=source_id:raise ValueError('identity_conflict')
                    for candidate in self.repository.rows(con,'customer'):
                        v=candidate['value']
                        if candidate['id']!=customer['id'] and v['country_code']==country and v.get('registration_id','').strip().casefold()==source_id:
                            raise ValueError('identity_conflict')
            else:
                if known_enterprise:raise ValueError('duplicate_customer')
                owner=self._owner(actor,value['owner_id'] or actor.employee_id,country)
                prefills={key:item for key,item in projection.get('prefills',{}).items() if key in {'name','registration_id','website','address','industry'}}
                dto=CustomerWrite(**dict(prefills,country_code=country,owner_id=owner))
                provenance=dict(kind='lead_projection',lead_ids=[value['lead_id']],source_fields=list(prefills),evidence=projection.get('provenance',{}))
                if enterprise_id:provenance['enterprise_id']=enterprise_id
                customer=self._customer(con,actor,dto.model_dump(mode='json'),provenance=provenance)
                self._save(con,actor,customer,'customer.convert')
            v=dict(lead_id=value['lead_id'],customer_id=customer['id'],country_code=country,owner_id=customer['value']['owner_id'],active=True,reason=value['reason'])
            if enterprise_id:v['enterprise_id']=enterprise_id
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
            try:self._get(con,actor,link['customer_id'],'customer')
            except ValueError as error:
                if str(error) not in {'not_found','source_ineligible','source_fields_denied','scope_forbidden'}:raise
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
                if value['country_code'] not in actor.countries or not customer or actor.role=='sales' and customer['value']['owner_id']!=actor.employee_id:continue
                # Link metadata is system-owned and contains no provider fields.
                try:p=self._projection(actor,value['lead_id'],preview=True);eligible=bool(p.get('eligible'))
                except ValueError:p={};eligible=False
                rows.append(dict(row,value=dict(value,owner_id=customer['value']['owner_id'],customer_status=customer['value']['status'],current_eligible=eligible,blocked_reasons=p.get('blocked_reasons') or ([p['blocked_reason']] if p.get('blocked_reason') else []),current_provenance=p.get('provenance',{}) if eligible else {})))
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
