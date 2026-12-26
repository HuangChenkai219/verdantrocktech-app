"""Native CRM-03 run, confined to an ephemeral fixture and the existing CRM-02 launcher."""
import asyncio
import http.client
import json
import os
import subprocess
import tempfile
from collections import Counter
from contextlib import ExitStack
from datetime import datetime,timedelta,timezone
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from fastapi.responses import JSONResponse

import desktop_crm02_host as base
import dev_crm_access as access
import dev_crm_transfer as transfer
from verdantrock_crm.models import CustomerWrite
from verdantrock_leads.lead_collection.contracts import stable_id
from verdantrock_leads.lead_collection.formal_leads import AdmissionField,DestinationReview,ProfileDestinationReview

ROOT=base.ROOT
OUT=ROOT/'.desktop-tools'/('ui-cards/crm03' if os.environ.get('VERDANTROCK_CARD_TEST')=='1' else 'crm03')
EXE=OUT/'bin/verdantrock-desktop.exe'
NOW=datetime.now(timezone.utc)
END=NOW+timedelta(hours=1)


def uid():
    return str(uuid4())


def regional(cc,name,code=''):
    row=dict(country_code=cc,enterprise_id=uid(),name=name,company_type='商品混凝土',
        address='合成企业路 8 号',address_type='工厂地址',product='混凝土',phone='Fixture only',
        source='https://fixture.invalid/list',segments=['mix'],email='',expiry='',attribution='隔离名录')
    if cc=='CN':row.update(city='广州市',province='广东省',uscc=code,
                            field_sources={'uscc':'https://registration.invalid/license','phone':'https://hidden.invalid/phone'})
    if cc=='VN':row['tax_id']=code
    return row


def singapore():
    entity=stable_id('registered_entity','SG-ACRA','202600001A')
    def field(kind,value,**kw):
        return dict(field=kind,source_provider='official_website',evidence_id=uid(),permission_id=uid(),
            expires_at=END,fact=dict(value=value,source_url='https://fixture.invalid/contact',
            observed_at=NOW,evidence_kind='official_company',**kw))
    fields=[dict(field('address','1 Fixture Street'),address_type='operating_place'),
        field('company_type','Ready-mixed concrete'),field('business_contact','sales@fixture.invalid',public_business_contact=True)]
    return dict(enterprise_id=entity,country_code='SG',uen='202600001A',name='SG Fixture Concrete',
        dataset_ids=['d_c0650f23e94c42e7a20921f4c5b75c24'],source_revision='fixture',
        identity_confirmed=True,commercial_relevance=True,identity_conflict=False,synthetic=True,qualification_fields=fields)


def admit(formal,actor,sg):
    identity=sg['enterprise_id']
    formal.review_destination(actor,uid(),DestinationReview(dataset_id=sg['dataset_ids'][0],
        review_reference='Fixture only',expires_at=END,lead_fields=['name','registration_id'],crm_fields=['name','registration_id']))
    for field in sg['qualification_fields']:
        formal.review_profile_destination(actor,uid(),ProfileDestinationReview(enterprise_id=identity,
            evidence_id=field['evidence_id'],evidence_revision=AdmissionField.model_validate(field).revision,
            review_reference='Fixture only',expires_at=END))
    formal.admit(actor,identity,uid(),formal.preview(actor,identity)['revision'],confirmed=True)


def run(folder,ui=True):
    # Generate a fresh SG-only owner, then exercise the scoped CRM approval in this fixture only.
    with patch.object(base,'MARKETS',['SG']):
        home,binding,actor=base.provision(folder)
    assert home.resolve().is_relative_to((ROOT/'.pytest-tmp').resolve())
    assert access.windows.local_workspace(create=False)==home
    # The real overview also requests the empty ACRA batch status.
    from test_task5_2_acra_service import setup_db
    from verdantrock_leads.b2b_sources.acra.isolated_candidates import CandidateStore,FILENAME
    engine,_,_=setup_db(home,FILENAME)
    engine.dispose()
    binding['candidate_authority']=CandidateStore.initialize_fixture(home/FILENAME).installed()
    admin=base.DevLocalOwner(home)
    worker=base.WorkerService(home/'worker.sqlite3')
    def simulated_review(directory,config,*args,**kwargs):
        assert directory==home and config==base.windows_dev.validate_local(home)
        return admin,admin.require_existing(config),worker
    sg=singapore()
    rows={'cn':[regional('CN','合成南方建材','91445300MA0000000F'),regional('CN','合成南方建材','91440800MA0000000B'),
                regional('CN','合成受限企业','CN-03'),regional('CN','合成同名企业')],
          'my':[regional('MY','MY Fixture Concrete')],'vn':[regional('VN','VN Fixture Concrete','0100000023')]}
    with admin.service.connect(True) as con:
        for cc,group in rows.items():
            for row in group:
                admin.service._insert(con,'formal_lead_admission_'+cc,actor.employee_id,
                    dict(grant=uid(),synthetic=True,until=END.isoformat()),row['enterprise_id'])
    def listing(cc,*,only_ids=None):
        return {cc:[row for row in rows[cc] if only_ids is None or row['enterprise_id'] in only_ids]}
    def malaysia(*args,only_ids=None,**kwargs):
        return dict(authorized=True,myhijau_authorized=True,cidb_authorized=False,cream_authorized=False,
                    items=listing('my',only_ids=only_ids)['my'])
    api=base.create_safe_api
    phases={}
    counters=Counter()
    def factory(*args,**options):
        options['candidate_stores'].update(candidate=binding['candidate'],protocol=binding['protocol'])
        app=api(*args,**options)
        formal=app.state.formal_leads
        formal.synthetic=True
        formal.source=lambda key:sg if key==sg['enterprise_id'] else None
        formal.source_many=formal._directory_sources=lambda ids:{i:formal.source(i) for i in ids}
        if not phases:
            admit(formal,actor,sg)
            for name,code in [('合成南方建材','91440800MA0000000B'),('合成同名企业','')]:
                app.state.crm.write_customer(actor.model_copy(update={'countries':['CN']}),uid(),
                    CustomerWrite(name=name,country_code='CN',registration_id=code,owner_id=actor.employee_id,
                                  independent_basis='隔离演练',sites=[dict(id=uid(),name='甲厂'),dict(id=uid(),name='乙厂')]))
        @app.middleware('http')
        async def lose_once(request,call_next):
            creating=request.url.path=='/v1/crm/lead-links' and request.method=='POST'
            if not creating or request.headers.get('X-Fixture-Replay'):
                response=await call_next(request)
                if request.url.path.startswith('/v1/crm/operations/') and response.status_code==200:
                    counters['reconciled']+=1
                return response
            if not counters['committed']:
                body=await request.body()
                headers={k:request.headers[k] for k in ('Authorization','Content-Type','Idempotency-Key','If-Match')}
                headers['X-Fixture-Replay']='true'
                def second_delivery():
                    # Exact same key and body as the in-flight native command. This server is disposable.
                    assert request.scope['server'][0]=='127.0.0.1'
                    with base.closing(http.client.HTTPConnection('127.0.0.1',request.scope['server'][1],timeout=20)) as c:
                        c.request('POST','/v1/crm/lead-links',body=body,headers=headers)
                        result=c.getresponse()
                        result.read()
                        return result.status
                response,status=await asyncio.gather(call_next(request),asyncio.to_thread(second_delivery))
                assert status==response.status_code==201
                counters['concurrent_same_key']+=1
            else:
                response=await call_next(request)
            if response.status_code==201:
                counters['committed']+=1
                if counters['committed']==2:
                    return JSONResponse({'error':{'code':'fixture_lost_response'}},503)
            return response
        return app
    with ExitStack() as stack:
        for target,value in [('dev_guangdong.Mainland.active',lambda self:True),
                ('dev_guangdong.Mainland.read',lambda self,**kw:listing('cn',**kw)['cn']),
                ('dev_vietnam.Vietnam.active',lambda self:True),
                ('dev_vietnam.Vietnam.combined',lambda self,*a,**kw:listing('vn',**kw)['vn']),
                ('dev_cidb.malaysia_directory',malaysia),('dev_crm_access.review',simulated_review),
                ('desktop_crm02_host.create_safe_api',factory)]:
            stack.enter_context(patch(target,value))
        assert access.decide()=='approved'
        def review(cc,row,revoke=False):
            transfer.decide(admin,base.windows_dev.validate_local(home),listing,cc+':'+row['enterprise_id'],
                fields=['name','industry']+(['registration_id'] if cc!='my' else []),authority_reference='Fixture authority only',
                until=NOW+timedelta(minutes=20) if cc=='my' else END,revoke=revoke)
        for cc,group in rows.items():
            for row in group:
                if row['name']!='合成受限企业':review(cc,row)
        account=access.DailyPrincipal(employee_id=actor.employee_id,role='admin',countries=base.MARKETS,shared_countries=['SG'])
        for phase in ['create','reopen','revoked']:
            if phase=='revoked':
                review('cn',rows['cn'][0],True)
                class Later(datetime):
                    @classmethod
                    def now(cls,tz=None):return (NOW+timedelta(minutes=30)).astimezone(tz)
                stack.enter_context(patch('dev_crm_transfer.datetime',Later))
            with base.host(home,binding) as (service,requests):
                from verdantrock_crm.models import LeadLinkPreview
                for cc,group in rows.items():
                    for row in group:
                        preview=service.preview_link(account,LeadLinkPreview(lead_id=cc+':'+row['enterprise_id']))
                        assert preview['eligible']==(row['name']!='合成受限企业' and not (phase=='revoked' and (row==rows['cn'][0] or cc=='my')))
                assert service.preview_link(account,LeadLinkPreview(lead_id=stable_id('formal_sales_lead',sg['enterprise_id'])))['eligible']
                print('isolated service ready',phase,flush=True)
                if not ui:return
                subprocess.run(['node',str(ROOT/'desktop/scripts/verify-crm-transfer.mjs'),str(home/'desktop-connection.json'),phase],
                    check=True,timeout=280,env=dict(os.environ,TEMP=str(folder),TMP=str(folder),TMPDIR=str(folder)))
                by_cc={cc:service.stats(account,cc)['customers'] for cc in base.MARKETS}
                assert by_cc==dict(CN=3,SG=1,MY=1,VN=1),by_cc
                assert len(service.active_links(account)['items'])==5
                with service.repository.connect() as con:
                    assert con.execute('pragma quick_check').fetchone()[0]=='ok'
                    assert con.execute('select count(*) from crm_receipts').fetchone()[0]==9
                    assert len(service.repository.rows(con,'lead_link'))==6
                phases[phase]=dict(customers=by_cc,active=5,receipts=9,api_requests={str(k):v for k,v in requests.items()})
    assert counters['concurrent_same_key']==1 and counters['committed']==6 and counters['reconciled']>=1,counters
    with base.closing(base.sqlite3.connect((home/'worker.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        assert db.execute('select count(*) from provider_usage').fetchone()[0]==0
    result=dict(synthetic=True,provider_usage=0,sha256=sha256(EXE.read_bytes()).hexdigest(),phases=phases,delivery=counters)
    (OUT/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')


if __name__=='__main__':
    import sys
    ui='--check-fixture' not in sys.argv
    assert not ui or EXE.is_file() and EXE.stat().st_nlink==1
    original=base.ws.ROOT
    try:
        temp=tempfile.TemporaryDirectory(prefix='crm03-',dir=ROOT/'.pytest-tmp')
        try:
            run(Path(temp.name).resolve(),ui)
        finally:
            for retry in range(40):
                base.gc.collect()
                try:
                    temp.cleanup()
                    break
                except PermissionError:
                    if retry==39:raise
                    base.time.sleep(.5)
    finally:
        base.ws.ROOT=original
