from types import SimpleNamespace
from threading import Event

from verdantrock_leads.lead_collection.daily_directory import DailyDirectory, SearchIndex


def item(i):
    return dict(id=str(i),enterprise_id=f'E{i}',name=f'派克 {i:07d} 示例',
        follow_up_stage='new' if i%2 else 'contacted',follow_up_priority='high' if i%3 else 'low',
        state='converted' if i%7==0 else 'prospect',
        profile_fields=[dict(field='address',value=f'Sample Park {i:07d}'),
                        dict(field='company_type',value=f'Type {i%6}'),
                        dict(field='business_contact',value=f'phone-{i:07d}@example.invalid')])


def test_directory_search_paging_short_queries_and_map_selection():
    idx=SearchIndex()
    try:
        idx.append([item(i) for i in range(10137)],True)
        assert idx.select(offset=10100)==([str(i) for i in range(10100,10137)],10137)
        assert idx.select(text='phone-0010136')==(['10136'],1)
        assert idx.select(text='PHONE-0010136',map_search=True)==([],0)
        assert idx.select(text='派克')[1]==10137
        assert idx.select(text='park 0010136',map_search=True)==(['10136'],1)
        assert idx.select(text='" OR *')==([],0)
        assert idx.select(ids=['1','3','70'],converted=True)==(['70'],1)
        assert idx.select(ids=['E70'],map_search=True)==(['70'],1)
        assert idx.select(ids=[],map_search=True)==([],0)
        assert idx.select(stage='new',industry='Type 1')[1]==1690
        idx.fts=False
        assert idx.select(text='PHONE-0010136')==(['10136'],1)
    finally:
        idx.db.close()


def test_directory_first_page_does_not_wait_for_index_and_version_changes_drop_old_search():
    owner=SimpleNamespace(employee_id='owner',role='admin',countries=['SG'])
    resume=Event()
    version=[0]
    calls=[]
    def read(actor, cursor, limit):
        calls.append((actor.employee_id,cursor,limit))
        if cursor is None and version[0]==0:
            return [item(i) for i in range(limit)],limit,60
        if cursor is not None:
            assert resume.wait(timeout=8)
            return [item(12345)],None,60
        return [item(2)],None,60
    directory=DailyDirectory(lambda:version[0],read,lambda:True)
    try:
        def query(idx,rows):
            return idx.select()[0], idx.size, idx.complete
        (page,count,complete),_=directory.read(owner,query)
        assert len(page)==50 and count==100 and not complete
        resume.set()
        directory.thread.join(timeout=5)
        assert directory.read(owner,query)[0][1:]==(101,True)
        version[0]+=1
        assert directory.read(owner,query)[0]==(['2'],1,True)
        assert directory.read(owner,lambda idx,_:idx.select(text='0012345'))[0]==([],0)
        owner.employee_id='replacement'
        directory.read(owner,query)
        assert calls[-1][0]=='replacement'
    finally:
        resume.set()
        directory.close()


def test_hot_window_drops_changed_pages_revisions_and_sessions(tmp_path,monkeypatch):
    import hashlib
    from datetime import datetime, timedelta, timezone
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/'scripts'))
    import dev_sg_bca_leads as live
    now = datetime.now(timezone.utc)
    scope = dict(issued_at=now.isoformat(), valid_until=(now+timedelta(hours=1)).isoformat())
    worker = SimpleNamespace(clock=lambda:now)
    owner = SimpleNamespace(directory=tmp_path)
    path = tmp_path/'synthetic.bin'
    path.write_bytes(b'synthetic')
    generation = [1]
    session = [True]
    fetches = []
    monkeypatch.setattr(live,'WorkerService',lambda p:worker)
    monkeypatch.setattr(live.flow,'current',lambda owner,service:scope)
    monkeypatch.setattr(live.flow,'current_scale',lambda owner,service:scope)
    monkeypatch.setattr(live.flow.dev,'cache_directory',lambda p:tmp_path)
    monkeypatch.setattr(live.flow,'_file',lambda *args:path)
    def source(owner,ids,on_page=None):
        fetches.append(ids)
        if path.read_bytes()!=b'synthetic':
            return {}
        on_page(scope,dict(execution='synthetic',sealed_sha256=hashlib.sha256(b'synthetic').hexdigest(),
                           expires=scope['valid_until']))
        return {k:k for k in ids}
    monkeypatch.setattr(live,'read_formal',source)
    window=live.DailyBcaProfiles(owner,lambda:generation[0],lambda:session[0])
    assert window.read(owner,('a','b'))=={'a':'a','b':'b'}
    assert window.read(owner,('a',))=={'a':'a'} and len(fetches)==1
    generation[0]+=1
    assert window.read(owner,('a',))=={'a':'a'} and len(fetches)==2
    path.write_bytes(b'different')
    assert not window.read(owner,('a',)) and len(fetches)==3
    path.write_bytes(b'synthetic')
    assert window.read(owner,('a',))=={'a':'a'}
    session[0]=False
    window.expire()
    assert not window.profiles


def test_catalog_accelerated_parser_has_same_validated_data():
    from pathlib import Path
    import yaml
    from verdantrock_leads.search_planning.catalog import Catalog,load_catalog
    cfg=Path(__file__).resolve().parents[1]/'config'
    text=(cfg/'global_catalog.yaml').read_text(encoding='utf8')
    assert load_catalog(cfg)==Catalog.model_validate(yaml.safe_load(text))
