"""Disposable Windows workspace for public enterprise archiving, one-click CRM and 30/90/365-day replay."""
from contextlib import ExitStack
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

import desktop_crm03_host as prior
from desktop_crm03_host import base,access,uid,ROOT
import dev_company_records as archive
from dev_myhijau import Directory
import dev_map_review
from verdantrock_leads.lead_collection.sg_bca import DATASET_ID
from verdantrock_leads.lead_collection.formal_leads import DestinationReview,AdmissionField,ProfileDestinationReview
from verdantrock_crm.models import FollowupWrite

OUT=ROOT/'.desktop-tools'/('ui-cards/crm031' if os.environ.get('VERDANTROCK_CARD_TEST')=='1' else 'crm031')
PERF=os.environ.get('VERDANTROCK_MAP_PERF_TEST')=='1'
DIRECTORY_TEST=os.environ.get('VERDANTROCK_CRM_DIRECTORY_TEST')=='1'
PLACE_TEST=os.environ.get('VERDANTROCK_PLACES_TEST')=='1'
PAGES=os.environ.get('VERDANTROCK_PAGE_TEST')=='1'
REFRESH_TEST=os.environ.get('VERDANTROCK_REFRESH_TEST')=='1'
if PERF:OUT=ROOT/'.desktop-tools'/('refresh012' if REFRESH_TEST else 'perf85' if PAGES else 'perf84' if PLACE_TEST else 'perf82' if DIRECTORY_TEST else 'perf81')/'crm031'
EXE=OUT/'bin/verdantrock-desktop.exe'


def approve_sg(formal,actor,sg):
    eid=sg['enterprise_id']
    formal.review_destination(actor,uid(),DestinationReview(dataset_id=DATASET_ID,
        review_reference='Offline test',expires_at=prior.END,lead_fields=['name','registration_id']))
    for field in sg['qualification_fields']:
        formal.review_profile_destination(actor,uid(),ProfileDestinationReview(enterprise_id=eid,
            evidence_id=field['evidence_id'],evidence_revision=AdmissionField.model_validate(field).revision,
            review_reference='Public corporate field only',expires_at=prior.END))
    formal.admit(actor,eid,uid(),formal.preview(actor,eid)['revision'],confirmed=True)


def run(folder,ui):
    with patch.object(base,'MARKETS',['SG']):
        home,binding,actor=base.provision(folder)
    assert home.resolve().is_relative_to((ROOT/'.pytest-tmp').resolve()) and access.windows.local_workspace(create=False)==home
    admin=base.DevLocalOwner(home)
    config=base.windows_dev.validate_local(home)
    who=admin.require_existing(config)
    if DIRECTORY_TEST:
        import dev_crm_assignees
        dev_crm_assignees.initialize(home,who,['测试甲','测试乙','测试丙'])
    worker=base.WorkerService(home/'worker.sqlite3')
    with patch.object(access,'review',lambda *a,**kw:(admin,who,worker)):
        assert access.decide()=='approved'
    dev_map_review.review.commit_review(admin,who,worker,config,rules=dev_map_review)
    # Time advances only on fixture clocks. The signed data and files are never retimed.
    archive.CompanyRecords.create(home/archive.DB_NAME,archive.account_binding(home,who))
    sg=prior.singapore()
    sg['dataset_ids']=[DATASET_ID]
    for entry in sg['qualification_fields']:entry['source_provider']='sg_bca'
    rows={'cn':[prior.regional('CN','合成华南管桩','91445300MA0000000F'),
                prior.regional('CN','合成受限企业','91440800MA0000000B')],
          'my':[prior.regional('MY','MY Fixture Concrete Manufacturing and Industrial Building Systems (Northern Region) SDN. BHD.')],
          'vn':[prior.regional('VN','VN Fixture Concrete','0100000023')]}
    for row in rows['cn']:
        row['field_sources']={'uscc':'https://registration.invalid/license'}
    with admin.service.connect(True) as db:
        for cc,group in rows.items():
            for row in group:
                product={'cn':'cn_gd_six','my':'myhijau','vn':'vn_materials'}[cc]
                if row['name']=='合成受限企业':product='cn_gd_readymix'
                admin.service._insert(db,'formal_lead_admission_'+cc,who['id'],
                    dict(enterprise_id=row['enterprise_id'],grant=uid(),provider=product,
                         synthetic=True,until=prior.END.isoformat()),row['enterprise_id'])
    principal=access.DailyPrincipal(employee_id=who['id'],role='admin',countries=base.MARKETS,shared_countries=['SG'])
    clock=[datetime.now(timezone.utc)]
    day=[0]
    real=base.create_safe_api
    current=[]
    def factory(*args,**kwargs):
        app=real(*args,**kwargs)
        current[:]=[app]
        if ui and PERF and PLACE_TEST and day[0]==0:
            # No live credentials or URLs. Use the real IPC and a tiny synthetic
            # MVT line, then fail the next session to verify offline fallback.
            import base64
            from verdantrock_leads.api.auth import ApiError
            class Preview:
                starts=0
                sent=0
                def available(self):
                    return dict(default_online=True,public=True)
                def submit(self,key,body):
                    response=dict(operation_id=key)
                    if body['action']=='global_open':
                        self.starts+=1
                        print('isolated foreground map',self.starts,flush=True)
                        return dict(response,status='ready',view=uid(),default_online=True)
                    if body['action']=='global_close':return dict(response,status='closed')
                    if body['action']=='public_search':
                        assert set(body)=={'action','query','confirmed'} and body['confirmed'] is True
                        assert body['query'] in ('样例公园','样例博物馆')
                        print('isolated public search confirmation',flush=True)
                        n=int(body['query']=='样例博物馆')
                        return dict(response,items=[dict(name=body['query'],public_id='place'+str(n),
                            xy=[13.39+n*.01,52.5],detail='合成公共地标')])
                    if body['action']=='public_route':
                        assert body==dict(start='place0',end='place1',confirmed=True,action='public_route')
                        print('isolated public route confirmation',flush=True)
                        return dict(response,journey=dict(engine='Valhalla Global',metres=680,seconds=180,
                            crs='WGS84',live_traffic=False,offsets=[12,23],geometry=[[13.39,52.5],[13.4,52.5]],
                            steps=[dict(instruction='沿测试道路行驶',roads=['测试道路'],turn=1,metres=680,
                                        seconds=180,from_index=0,to_index=1)]))
                    if self.starts==(2 if PAGES else 3):raise ApiError('map_online_unavailable',503)
                    self.sent+=1
                    geom=bytes([9,20,20,10,192,62,192,62])
                    feature=bytes([24,2,34,len(geom)])+geom
                    name=b'transportation'
                    layer=bytes([120,2,10,len(name)])+name+bytes([18,len(feature)])+feature
                    raw=bytes([26,len(layer)])+layer
                    return dict(response,remaining=256-self.sent,packet=base64.b64encode(raw).decode())
            app.state.enterprise_map.online=Preview()
            app.state.mock_world_tiles=True
        if ui and day[0]==0 and os.environ.get('VERDANTROCK_CARD_TEST')=='1':
            # One read failure and a slow successful read, only for this isolated fixture.
            import asyncio
            seen=0
            @app.middleware('http')
            async def slow_first_status(request,call_next):
                nonlocal seen
                if request.method=='GET' and request.url.path=='/v1/crm/lead-links/status':
                    seen+=1
                    if seen==1:
                        print('Synthetic association status unavailable',flush=True)
                        return base.JSONResponse({'api_version':'lead-http.v1','request_id':uid(),
                            'error':{'code':'directory_unavailable','fields':[]}},503)
                    if seen==2:
                        await asyncio.sleep(3.5)
                        print('Synthetic slow association check completed',flush=True)
                return await call_next(request)
        if ui and PERF and day[0]==90:
            @app.middleware('http')
            async def count_reads(request,call_next):
                if request.method=='GET' and request.url.path in (
                    '/v1/enterprise-map','/v1/formal-leads','/v1/crm/customers','/v1/china',
                    '/v1/vietnam','/v1/malaysia-leads'):
                    print('isolated list read',request.url.path,flush=True)
                return await call_next(request)
        store=app.state.company_records
        store.clock=lambda:clock[0]
        formal=app.state.formal_leads
        formal.synthetic=True
        formal.clock=lambda:clock[0]
        formal.source=lambda k:sg if k==sg['enterprise_id'] and not day[0] else None
        def provider(ids):
            if day[0]==90:raise OSError('fixture offline')
            return {k:formal.source(k) for k in ids}
        formal.source_many=formal._directory_sources=provider
        if not day[0]:
            approve_sg(formal,actor,sg)
            clock[0]=datetime.now(timezone.utc)
        for provider in (app.state.enterprise_map,app.state.myhijau,app.state.china.six):
            provider.worker.clock=lambda:clock[0]
        return app
    def listing(cc,only_ids=None):
        if day[0]:return []
        return [row for row in rows[cc] if only_ids is None or row['enterprise_id'] in only_ids]
    def malaysia(*a,only_ids=None,**kwargs):
        return dict(authorized=not day[0],items=listing('my',only_ids),myhijau_authorized=not day[0],
                    cidb_authorized=False,cream_authorized=False)
    results={}
    with ExitStack() as stack:
        for target,func in [('dev_guangdong.Mainland.active',lambda _:not day[0]),
                ('dev_guangdong.Mainland.read',lambda _,only_ids=None:listing('cn',only_ids)),
                ('dev_vietnam.Vietnam.active',lambda _:not day[0]),
                ('dev_vietnam.Vietnam.combined',lambda *a,only_ids=None,**kw:listing('vn',only_ids)),
                ('dev_cidb.malaysia_directory',malaysia),('dev_myhijau.Directory.read',lambda _:listing('my')),
                ('dev_cidb.read_available',lambda obj:listing('my') if type(obj) is Directory else {}),
                ('desktop_crm02_host.create_safe_api',factory)]:
            stack.enter_context(patch(target,func))
        if PERF:
            # Disposable local tiles only. No access to installed real-world packs.
            def tile(root,bbox,zoom):
                left,bottom,right,top=bbox
                return dict(land=[],roads=[[3,'示例路',[(left,bottom),(right,top)]]],
                            labels=[],packs=['fixture'],outlines=[])
            stack.enter_context(patch('dev_enterprise_map.layer',tile))
            if PLACE_TEST:
                from dev_enterprise_map import directory_view
                def mapped(service):
                    return dict(directory_view(service),routing=['guangdong'])
                def place(service,country,query):
                    service.authorize()
                    items=[dict(name='样例花园北门',region='广东省',address='出入口 · 测试路',
                                point=[113.265,23.131],kind='gate')] if '样例花园' in query else []
                    return dict(items=items,crs='WGS84',country=country)
                stack.enter_context(patch('dev_enterprise_map.directory_view',mapped))
                stack.enter_context(patch('dev_visit_search.search',place))
        for days in (0,30,90,365):
            day[0]=days
            clock[0]=datetime.now(timezone.utc)+timedelta(days=days)
            with base.host(home,binding,test_notebook=ui and PLACE_TEST and PERF) as (crm,requests):
                app=current[0]
                state=app.state
                if days==0:
                    directory=state.myhijau
                    directory.cache.mkdir(exist_ok=True)
                    temp=directory.path(uid())
                    temp.write_bytes(b'isolated expired transport fragment')
                state.company_records.enforce()
                state.refresh_companies()
                state.myhijau.cleanup()
                assert temp.exists()==(days==0)
                expected=5 if not days else 4
                assert sum(len(state.company_records.directory(cc)) for cc in ('cn','my','vn','sg'))==4
                enterprise_map=state.enterprise_map
                snapshot=enterprise_map.snapshot()
                assert snapshot['total']==expected
                cn=next(x for x in snapshot['items'] if x['name']=='合成华南管桩')
                if not days:
                    enterprise_map.save(uid(),dict(id=cn['id'],address_key=cn['address_key'],address=cn['address'],
                        revision=0,confirmed=True,crs='WGS84',purpose='business',lon=113.26,lat=23.13))
                    snapshot=enterprise_map.snapshot()
                    cn=next(x for x in snapshot['items'] if x['name']=='合成华南管桩')
                assert len(cn['locations'])==1 and cn['locations'][0]['lon']==113.26
                print('day',days,'map',expected,'stored',4,'temporary file',temp.exists(),flush=True)
                if ui:
                    subprocess.run(['node',str(ROOT/'desktop/scripts/verify-crm-archive.mjs'),
                        str(home/'desktop-connection.json'),str(days)],check=True,timeout=300,
                        env=dict(os.environ,TEMP=str(folder),TMP=str(folder),TMPDIR=str(folder)))
                    assert len(crm.active_links(principal)['items'])==4
                    assert all(crm.stats(principal,cc)['customers']==1 for cc in base.MARKETS)
                    cid=crm.active_links(principal)['items'][cn['id']]
                    if days==0:
                        crm.write_followup(principal,uid(),FollowupWrite(customer_id=cid,content='合成业务记录',
                            status='completed',followed_at=clock[0],due_at=clock[0],method='phone'))
                    assert crm.followups(principal,country_code='CN',customer_id=cid)['total']==1
                    if days==365:
                        state.company_records.restrict(cn['id'],['name'],'synthetic withdrawal')
                        assert crm.get_customer(principal,cid)['value']['source_status']=='restricted'
                        assert crm.followups(principal,country_code='CN',customer_id=cid)['items'][0]['value']['content']=='合成业务记录'
                results[days]=dict(visible=expected,master=4,old_cache=temp.exists(),location_preserved=True,
                    stale=cn.get('freshness'),active=len(crm.active_links(principal)['items']),api={str(k):v for k,v in requests.items()})
            current.clear()
    if ui:
        with base.closing(base.sqlite3.connect((home/'worker.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
            assert db.execute('select count(*) from provider_usage').fetchone()[0]==0
        with base.closing(base.sqlite3.connect((home/'crm.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
            assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
            assert db.execute('select count(*) from crm_active_links').fetchone()[0]==4
            if PAGES:
                assert db.execute("select count(*) from crm_audit where action='customer.recycle'").fetchone()[0]==2
                assert db.execute("select count(*) from crm_audit where action='customer.restore'").fetchone()[0]==2
                assert db.execute("select count(*) from crm_audit where action='customer.assign'").fetchone()[0]==4
            assert db.execute('select count(*) from crm_receipts').fetchone()[0]==(17 if PAGES else 13)
            assert db.execute("select count(*) from crm_objects where kind='customer'").fetchone()[0]==4
            assert db.execute("select count(*) from crm_objects where kind='lead_link'").fetchone()[0]==8
        result=dict(synthetic=True,sha256=sha256(EXE.read_bytes()).hexdigest(),checks=results,
                provider_usage=0,history_survived=True,receipts=17 if PAGES else 13,customers=4,relationships=8,crm_integrity='ok')
        (OUT/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')


if __name__=='__main__':
    ui='--check-fixture' not in sys.argv
    assert not ui or EXE.is_file() and EXE.stat().st_nlink==1
    original=base.ws.ROOT
    temp=tempfile.TemporaryDirectory(prefix='crm031-',dir=ROOT/'.pytest-tmp')
    try:run(Path(temp.name).resolve(),ui)
    finally:
        base.ws.ROOT=original
        for retry in range(40):
            base.gc.collect()
            try:
                temp.cleanup()
                break
            except PermissionError:
                if retry==39:raise
                base.time.sleep(.5)
