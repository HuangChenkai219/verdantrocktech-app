"""Map transport regression suite. No public network or owner authority."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
from types import SimpleNamespace
import sys
from uuid import uuid4

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))


def test_interactive_map_ledger_uses_the_same_fences_without_a_daily_cap(tmp_path):
    from verdantrock_leads.multi_source.usage import UsageLedger
    from verdantrock_leads.multi_source.types import ProviderError
    from verdantrock_leads.multi_source.config import Limits
    path=tmp_path/'test.sqlite3'
    ledger=UsageLedger(path)
    key=str(uuid4())
    with pytest.raises(ProviderError):ledger.reserve_map_view(key,'view')
    guards=[]
    ledger=UsageLedger(path,reservation_guard=lambda *a:guards.append(a[1:]))
    with ledger.connect() as db:
        now=datetime.now(timezone.utc).isoformat()
        db.executemany("INSERT INTO provider_usage VALUES(NULL,'openfreemap',?,?,'view','interactive',0,'ok',0)",
            [(str(uuid4()),now)]*1001)
    ticket=ledger.reserve_map_view(key,'view')
    assert guards==[('openfreemap',key,'view',0)]
    ledger.finish(ticket,'ok')
    with pytest.raises(ProviderError):ledger.reserve_map_view(key,'view')
    with pytest.raises(ProviderError):ledger.reserve_map_view(str(uuid4()),'collect')
    with pytest.raises(ProviderError):ledger.reserve('openfreemap',str(uuid4()),'view','free',0,Limits(max_requests_per_day=256))
    assert ledger.summary('openfreemap')['requests']==1002


def test_cached_public_tiles_coalesce_and_failures_do_not_poison_other_tiles():
    import dev_map_online as online
    from concurrent.futures import ThreadPoolExecutor
    from time import sleep
    cache=online.TileCache(max_bytes=16)
    calls=[]
    def load():
        calls.append(1);sleep(.04);return b'content'
    with ThreadPoolExecutor(max_workers=5) as jobs:
        assert list(jobs.map(lambda _:cache.get('a',load),range(5)))==[b'content']*5
    assert len(calls)==1
    with pytest.raises(ValueError):cache.get('b',lambda:int('bad'))
    assert cache.get('a',load)==b'content' and len(calls)==1
    assert cache.get('b',load)==b'content' and len(calls)==2
    cache.get('c',load);cache.get('a',load)
    assert len(calls)==4
    cache.clear()
    cache.get('a',load)
    assert len(calls)==5


def test_global_search_is_explicit_and_routes_only_verified_public_tokens():
    from dev_public_places import places,PublicPlaces
    from verdantrock_leads.api.auth import ApiError
    import json
    response={'type':'FeatureCollection','features':[
        {'properties':{'name':'Museum','type':'other'},'geometry':{'type':'Point','coordinates':[13.39,52.5]}},
        {'properties':{'name':'Park','type':'other'},'geometry':{'type':'Point','coordinates':[13.4,52.52]}},
        {'properties':{'name':'House','type':'house'},'geometry':{'type':'Point','coordinates':[13.41,52.52]}}]}
    requests=[]
    def send(scope,key,source,channel,url,parse):
        requests.append(url)
        return parse(json.dumps(response).encode()) if channel=='search' else {'ok':True}
    api=PublicPlaces(None,SimpleNamespace(fetch=send))
    scope=dict(public=True,revision='first')
    search=dict(action='public_search',query='Museum Berlin',confirmed=True)
    for bad in [dict(confirmed=False),dict(customer='private'),dict(query='example@example.invalid'),dict(query='13.394, 52.553')]:
        with pytest.raises(ApiError):api.submit(scope,'test',search|bad)
    assert not requests
    hits=api.submit(scope,'test',search)['items']
    assert len(hits)==2
    route=dict(action='public_route',start=hits[0]['public_id'],end=hits[1]['public_id'],confirmed=True)
    for bad in [dict(confirmed=False),dict(start=[13.4,52.3]),dict(end='user-mark'),dict(device=True),dict(address='a')]:
        with pytest.raises(ApiError):api.submit(scope,'test',route|bad)
    with pytest.raises(ApiError):api.submit(dict(scope,revision='different'),'test',route)
    assert len(requests)==1
    assert api.submit(scope,'test',route)['journey']=={'ok':True}
    assert len(requests)==2 and not any(v in requests[-1] for v in ('Museum','Park','Berlin',route['start'],route['end']))


def test_named_public_landmark_can_be_an_address_but_a_house_is_not_a_landmark():
    from dev_public_places import places
    import json
    def item(key,value,name):
        return dict(properties=dict(type='house',name=name,osm_key=key,osm_value=value),
                    geometry=dict(type='Point',coordinates=[13.3777,52.5162]))
    response=dict(type='FeatureCollection',features=[
        item('historic','city_gate','Example gate'),
        item('building','house','Test house'),item('building','apartments','Test apartments')])
    assert [x['name'] for x in places(json.dumps(response).encode())]==['Example gate']


def test_tile_activity_does_not_invalidate_lead_permissions_but_revocation_does(tmp_path):
    from dev_display_cache import worker_revision
    import sqlite3
    f=tmp_path/'worker.sqlite3'
    with sqlite3.connect(f) as db:
        db.executescript("""CREATE TABLE worker_authorizations(id,revoked);
          CREATE TABLE provider_usage(id,provider,status);
          INSERT INTO worker_authorizations VALUES(1,0);""")
    original=worker_revision(f)
    with sqlite3.connect(f) as db:db.execute("insert into provider_usage values(1,'openfreemap','ok')")
    assert original==worker_revision(f)
    with sqlite3.connect(f) as db:db.execute('update worker_authorizations set revoked=1')
    assert original!=worker_revision(f)


def test_city_names_lookup_is_offline_and_searchable_in_multiple_scripts(tmp_path):
    from dev_world_cities import build,search,FILE,SOURCE
    from zipfile import ZipFile
    from io import BytesIO
    import sqlite3
    data=BytesIO()
    row=['1','München','Munich','慕尼黑,Munich','48.1','11.6','P','PPLA','DE','','02','','','','1400000','','','Europe/Berlin','2025-01-01']
    with ZipFile(data,'w') as z:z.writestr('cities500.txt','\t'.join(row))
    with sqlite3.connect(tmp_path/FILE) as db:
        assert build(db,data.getvalue())==1
        db.execute('CREATE TABLE metadata(version,source,revision)')
        db.execute("INSERT INTO metadata VALUES(1,?,'current')",(SOURCE,))
    service=SimpleNamespace(root=lambda _:tmp_path,authorize=lambda:({'revision':'current'},None))
    for term in ('Munich','慕尼黑','München'):
        assert search(service,term)['items'][0][:3]==['DE','慕尼黑','München']
    service.authorize=lambda:({'revision':'other'},None)
    assert not search(service,'Munich')['items']


def test_foreground_tiles_progress_concurrently_without_saving_queries(tmp_path,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    import json
    from verdantrock_leads.multi_source.usage import UsageLedger
    from dev_map_transport import MapTransport
    from dev_global_basemap import tile_url
    import dev_map_transport as transport
    from dev_map_online_review import intent
    db=UsageLedger(tmp_path/'usage.db')
    gate=Event()
    slow_started=Event()
    scope=intent(dict(binding={'owner':'dummy'},revision='parent'),str(uuid4()))
    directory=SimpleNamespace(owner=SimpleNamespace(directory=tmp_path),authorize=lambda:(scope,None),
        worker=SimpleNamespace(path=db.path,store=db,_emergency_gate=lambda con,p:None))
    client=MapTransport(directory)
    class Packet:
        status_code=200
        headers={}
        def __init__(self,slow):
            self.slow=slow
            self.raw=self
            self.sent=False
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def read1(self,*args,**kwargs):
            if self.sent:return b''
            self.sent=True
            if self.slow:
                slow_started.set()
                assert gate.wait(8)
            return b'synthetic-test-tile'
    def fake(self,url,**kwargs):
        assert kwargs['allow_redirects'] is False
        return Packet(url.endswith('2/2/2.pbf'))
    monkeypatch.setattr(transport.requests.Session,'get',fake)
    def get(x):
        url=tile_url('https://tiles.openfreemap.org/planet/test/{z}/{x}/{y}.pbf',2,x,2)
        return client.fetch(scope,str(uuid4()),'openfreemap','view',url,lambda packet:len(packet))
    with ThreadPoolExecutor(max_workers=3) as pool:
        slow=pool.submit(get,2)
        try:
            assert slow_started.wait(5)
            quick=[pool.submit(get,x) for x in (0,1)]
            assert all(f.result(timeout=4)==19 for f in quick)
            assert not slow.done()
        finally:gate.set()
        assert slow.result()==19
    assert db.summary('openfreemap')['requests']==3 and db.summary()['estimated_usd']==0
    logged=next(tmp_path.glob('map-receipts-*.jsonl')).read_text()
    assert 'synthetic-test-tile' not in logged and 'https://' not in logged
    assert all(json.loads(line)['body_bytes']==19 for line in logged.splitlines())
    assert len(logged.splitlines())==3
