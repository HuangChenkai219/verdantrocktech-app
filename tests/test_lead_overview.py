"""Aggregate visible formal leads only. No deployed owner or network access."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))

TODAY = datetime(2026,12,21,12,tzinfo=timezone(timedelta(hours=8)))


def source():
    db=sqlite3.connect(':memory:')
    db.execute("CREATE TABLE objects(kind,natural_key,owner,created_at,updated_at)")
    for market, identity, at, owner in [
        ('','A','2026-12-21T00:02:00+08:00','owner'),
        ('_my','A','2026-12-20T16:04:00+00:00','owner'),
        ('_cn','Z','2026-12-15T00:00:00+08:00','owner'),
        ('_vn','V','2026-12-14T22:59:59+08:00','owner'),
        ('_vn','old','2026-03-03T00:00:00+00:00','owner'),
        ('_cn','held','2026-12-21T01:02:00+08:00','owner'),
        ('_my','other','2026-12-21T02:02:00+08:00','other-owner'),
    ]:
        db.execute('INSERT INTO objects VALUES (?,?,?,?,?)',('formal_lead_admission'+market,
                    identity,owner,at,TODAY.isoformat()))
    return db


def test_scoped_first_admission_across_timezones_and_missing_days():
    from dev_lead_overview import aggregate
    with source() as db:
        stats=aggregate(db,'owner',{'sg':['A'],'my':['A','A'],'vn':['V','old'],'cn':['Z']},TODAY)
    assert stats['total']==5
    assert stats['countries']==dict(sg=1,my=1,vn=2,cn=1)
    assert len(stats['days'])==30 and stats['days'][-1]==dict(date='2026-12-21',count=2)
    assert sum(r['count'] for r in stats['days'][-7:])==3
    assert sum(r['count'] for r in stats['days'])==4
    assert stats['days'][-2]['count']==0
    assert 'owner' not in str(stats) and 'held' not in str(stats)


def test_missing_dates_do_not_turn_into_a_false_zero():
    from dev_lead_overview import aggregate
    with source() as db:
        assert aggregate(db,'owner',{'my':['other']},TODAY)['days'] is None
        assert aggregate(db,'owner',{'cn':['not-present']},TODAY)['days'] is None
        db.execute("UPDATE objects SET created_at='broken' WHERE natural_key='Z'")
        assert aggregate(db,'owner',{'cn':['Z']},TODAY)['days'] is None
        empty=aggregate(db,'owner',{'sg':[]},TODAY)
        assert empty['total']==0 and len(empty['days'])==30


def test_directory_incomplete_never_publishes_partial_sg_or_regional_total():
    from dev_lead_overview import visible_counts
    directory=SimpleNamespace(read=lambda who,fn:(fn(SimpleNamespace(complete=False),None),'v1'),
                              check=lambda who,key:None)
    formal=SimpleNamespace(directory=directory)
    owner=SimpleNamespace(employee_id='owner',countries=['SG'])
    assert visible_counts(formal,owner,lambda:pytest.fail('premature regional read'),trend=True)==dict(total=None,partial=True)
