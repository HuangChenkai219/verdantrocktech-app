"""Only in-memory fixtures for the two directed contact probes."""
from types import SimpleNamespace

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from verdantrock_leads.multi_source.overture_controlled import TrialError
from verdantrock_leads.multi_source.overture_controlled.parquet import RangeFile
from verdantrock_leads.worker import sg_contact_footer as probe
from verdantrock_leads.worker import sg_contact_email as mail
from verdantrock_leads.lead_collection.contracts import stable_id


def tsv(key='email', email='info@example.org', rows=1):
    return (f'@type\t@id\tname\toperator\tindustrial\tman_made\tproduct\t{key}\n'
            + f'node\t123\tDemo\tDemo\tconcrete_plant\t\t\t{email}\n'*rows).encode()


@pytest.mark.parametrize('key', mail.KEYS)
def test_mail_isolated(key):
    q = mail.query(key, (103.73,1.33,103.74,1.34))
    assert f'"{key}"~"^' in q and '$",i]' in q and q.endswith('out 10;')
    other = next(k for k in mail.KEYS if k != key)
    assert f'"{other}"' not in q
    assert mail.parse(tsv(key),key)[0].email=='info@example.org'
    with pytest.raises(ValueError):
        mail.parse(tsv(other),key)
    with pytest.raises(ValueError):
        mail.parse(tsv(key,rows=11),key)


@pytest.mark.parametrize('value',['info@example.org;private@example.org','test@example.org',
                                   'sales+test@example.org','info@example.org\tprivate@example.org'])
def test_mail_mixed_values(value):
    with pytest.raises(ValueError):
        mail.parse(tsv(email=value),'email')


def test_mail_dedup_and_review():
    records = [mail.parse(tsv(key),key)[0] for key in mail.KEYS]
    place = dict(provider='osm',id=stable_id('map_place','osm',records[0].source_record_id),
                 relationship_reviewed=True)
    row = dict(name='Demo',synthetic=False,enterprise_id='test',review_status='evidence_usable',
               status='consistent',locations=[place],source_observations=[])
    def lookup(_):
        return dict(items=[row],next_offset=None,partial=False)
    for prior,field in ((True,'known_contacts'),(False,'new_email_entities'),(None,'pending_baseline')):
        result = mail.summarize(records,lookup,lambda _:prior)
        assert result[field]==1 and result['records']==2 and result['unresolved']==0
    place['relationship_reviewed']=False
    result = mail.summarize(records,lookup,lambda _:False)
    assert result['unresolved']==2 and result['new_email_entities']==0


def test_mail_hard_limit(monkeypatch):
    from io import BytesIO
    response = BytesIO(b'a'*(mail.CAP+1))
    response.status = 200
    response.headers = {'Content-Type':'text/csv'}
    client = SimpleNamespace(request=lambda *a,**k:None, getresponse=lambda:response,close=lambda:None)
    monkeypatch.setattr(mail.http.client,'HTTPSConnection',lambda *a,**k:client)
    consumed = [0]
    context = SimpleNamespace(service=SimpleNamespace(provider_registry=None),check=lambda:None,execution_id='fixture')
    with pytest.raises(mail.WorkerError):
        mail._receive(context,0,consumed)
    bbox = (103.73,1.33,103.74,1.34)
    monkeypatch.setattr(mail,'trial_scope',lambda:dict(bbox=bbox))
    context.service.provider_registry = mail.MailRegistry(SimpleNamespace(
        execution='fixture',payload=dict(queries=[mail.query('email',bbox)])))
    assert mail._receive(context,0,consumed)[2:]==(None,'too_large')
    assert consumed==[mail.CAP]


def test_fixed_probe_envelope():
    assert len(probe.RANGES) == 10
    assert sum(b-a+1 for a,b in probe.RANGES[1:]) == 1_636_000
    for index, interval in enumerate(probe.RANGES):
        probe.check_range(index, interval)
        with pytest.raises(TrialError):
            probe.check_range(index, (100,200))
    with pytest.raises(TrialError):
        probe.check_range(10, None)


def test_mail_task_budget_and_default_worker_rejection():
    from datetime import date
    from verdantrock_leads.worker.service import WorkerService
    spec = mail.TaskSpec(provider='osm',handler='provider',osm_email_scope_sha256='f'*64,
        scope=dict(country_code='SG',region='sg_west_tile8',providers=['osm'],
                   industries=['ready_mix_concrete','precast_concrete','cement'],purposes=['contact_evidence']),
        schedule=mail.DailySchedule(anchor_date=date(2026,12,12)),timeout_seconds=100,
        limits=dict(max_requests=2,max_records=20,max_bytes=131072,max_cost_usd=0))
    with pytest.raises(mail.WorkerError):
        WorkerService._provider_gate(SimpleNamespace(provider_registry=None,collection_only=False),spec)
    for key in ['max_requests','max_records','max_bytes']:
        data = spec.model_dump()
        data['limits'][key] += 1
        with pytest.raises(ValueError):
            mail.TaskSpec.model_validate(data)


def test_probe_only_reads_footer(monkeypatch):
    buf = pa.BufferOutputStream()
    pq.write_table(pa.table({'phones':[['fixture']], 'emails':[['fixture']],
        'sources':[[dict(property='fixture', dataset='fixture', license='fixture')]]}), buf)
    raw = buf.getvalue().to_pybytes()
    start = len(raw)-8-int.from_bytes(raw[-8:-4], 'little')
    seen = []
    def get(operation, url, *, byte_range, asset):
        a,b = byte_range
        assert b < 4 or a >= start
        seen.append((a,b))
        return raw[a:b+1]
    campaign = SimpleNamespace(snapshot=lambda:dict(state=dict(footer_policy='checkpoint_before_decode')),
        caps=SimpleNamespace(max_response_bytes=probe.STEP), checkpoint_footer=lambda digest:None)
    http = SimpleNamespace(campaign=campaign, worker_bound=True, get=get)
    with RangeFile(http, dict(url='fixture',size=len(raw))) as stream:
        with pq.ParquetFile(stream,pre_buffer=False) as reader:
            info, = probe.describe(stream, reader.metadata, (0,))
        assert len(info['chunks']) == 5
        assert all(4 <= c['offset'] < start for c in info['chunks'].values())
        assert info['estimates']['contacts']['bytes'] > 0
    assert len(seen)==3
    with pytest.raises(TrialError):
        probe.inspect_footer(http,SimpleNamespace(etag='changed'), 'original')
    assert len(seen)==3
