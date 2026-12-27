"""Read projection freshness without production data or an external service."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from dev_display_cache import DisplayWindow, contents, next_boundary
from verdantrock_leads.api.auth import ApiError


def test_scoped_coalesced_reads_and_revocation(tmp_path):
    start=now=datetime.now(timezone.utc)
    permitted=True
    path=tmp_path/'view.dpapi'
    path.write_bytes(b'one')
    runs=[]
    def build():
        runs.append(1)
        return len(runs)
    view=DisplayWindow(lambda:contents([tmp_path]),lambda:permitted,
                       lambda t:start+timedelta(seconds=20 if t==start else 40),clock=lambda:now)
    with ThreadPoolExecutor(max_workers=6) as jobs:
        assert list(jobs.map(lambda _:view.read('cn',build),range(6)))==[1]*6
    assert view.read('map',lambda:view.read('cn',build))==1
    path.write_bytes(b'changed')
    assert view.read('cn',build)==2
    assert not view.items.get('map')
    assert view.read('cn',build,fresh=True)==3
    now+=timedelta(seconds=20)
    assert view.read('cn',build)==4
    permitted=False
    with pytest.raises(ApiError):view.read('cn',build)
    assert not view.items


def test_deadlines_errors_and_clock_rollback():
    import sqlite3
    from types import SimpleNamespace
    start=now=datetime(2026,12,2,8,tzinfo=timezone.utc)
    db=sqlite3.connect(':memory:')
    db.execute('create table objects(kind,value)')
    db.execute('insert into objects values(?,?)',('grant','{"window":{"until":"2026-12-02T16:01:00+08:00"}}'))
    owner=SimpleNamespace(service=SimpleNamespace(connect=lambda:db))
    assert next_boundary(owner,None,start)==start+timedelta(minutes=1)
    view=DisplayWindow(lambda:1,lambda:True,lambda t:next_boundary(owner,None,t),clock=lambda:now)
    with pytest.raises(ValueError):view.read('vn',lambda:int('bad'))
    assert view.read('vn',lambda:1)==1
    now-=timedelta(seconds=1)
    assert view.read('vn',lambda:2)==2
    db.close()


def test_change_while_building_discards_old_projection():
    generation=[1]
    def read():
        before=generation[0]
        generation[0]=2
        return before
    view=DisplayWindow(lambda:generation[0],lambda:True,lambda t:t+timedelta(hours=1))
    assert view.read('my',read)==2
    assert view.read('my',lambda:0)==2


def test_one_time_admin_policy_does_not_extend_general_download_scope():
    from dev_map_assets import allowance
    from dev_map_admin import AdminAssets,KEY,URL
    from verdantrock_leads.worker.contracts import WorkerError
    assert AdminAssets.permitted_url(KEY,URL)
    assert not AdminAssets.permitted_url(KEY,URL+'?extra')
    assert AdminAssets.allowance(KEY,0,[])==25_000_000
    with pytest.raises(WorkerError):allowance(KEY,0,[])
    for prior in ('ok','network_error','UNKNOWN','reserved'):
        with pytest.raises(WorkerError):AdminAssets.allowance(KEY,0,[prior])


def test_geographic_cache_changes_with_local_index(tmp_path):
    from dev_map_layers import layer
    coast=tmp_path/'land.geojson'
    coast.write_text('{"type":"FeatureCollection","features":[]}')
    box=(110,21,114,24)
    first=layer(tmp_path,box,10)
    assert layer(tmp_path,box,10) is first
    coast.write_text('{"type":"FeatureCollection","features":[{"type":"Feature","properties":{},"geometry":{"type":"Polygon","coordinates":[[[111,22],[112,22],[112,23],[111,22]]]}}]}')
    assert layer(tmp_path,box,10)['land'] and not first['land']
