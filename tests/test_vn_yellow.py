from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))


def test_scoped_priority():
    from verdantrock_leads.lead_collection.router import CountrySourceRouter
    assert CountrySourceRouter.plan_vietnam(Path('config'), country_code='VN', provider='vn_yellowpages') == (
        '491959', '3092245', '67210')


def test_two_profiles_one_tax_and_distinct_legal_owners():
    from verdantrock_leads.lead_collection.vn_yellow import match
    old=dict(enterprise_id='original', name='Công ty CP Xây dựng Mẫu', tax_id='3001778373',
             address='ABC', website='same.example', phone='123', email='')
    assert match(dict(old, name='Other listing'), [old])=='original'
    assert not match(dict(old, name='Công ty TNHH Mẫu',tax_id='0700894578'), [old])
    assert not match(dict(old, name='Công ty TNHH Mẫu',tax_id=''), [old])
    assert match(dict(old, name='Công Ty Cổ Phần XD Mẫu', tax_id=''), [old])=='original'
    assert match(dict(old, tax_id='', address='Another',phone=''), [old])=='review'


def test_reviewed_projection_excludes_others_and_collapses_cross_listings():
    from verdantrock_leads.lead_collection.vn_yellow import reviewed
    row=dict(group='YP',name='Công ty Cổ phần Ví dụ',phone_vn='0901234567',address='Đà Nẵng',
             listing_id='321',source_url='https://trangvangvietnam.com/listings/321/test.html',
             positions=['C2','P4'],screen='candidate',business='商品混凝土、离心管桩',note='列明生产',sponsored=False)
    batch=reviewed([row,dict(row,group='SL'),dict(row,screen='exclude',business='经销')])
    assert len(batch)==2 and not batch[1]['row']
    assert batch[0]['categories']==['491959','67210']
    assert batch[0]['row']['tax_id']=='' and batch[0]['row']['segments']==['spun','mix']
    with pytest.raises(ValueError):
        reviewed([dict(row,source_url='https://trangvangvietnam.com.example/listings/321/test.html')])


def test_scoped_links_and_evidence():
    from verdantrock_leads.lead_collection.vn_yellow import directory, profile
    url='https://trangvangvietnam.com/categories/491959/coc-be-tong-ly-tam'
    pages,details=directory('''<a href="?page=2">2</a><a href="https://example.com/listings/11/a.html">ads</a>
        <a href="/listings/123/a.html">featured</a><a href="/listings/456/b.html">regular</a>
        <a href="/listings/123/a.html">read</a><a href="/categories/51/other?page=2">other</a>''',url)
    assert list(pages)==[2] and list(details)==['123','456']
    html='''<h1>Công Ty TNHH Ví Dụ</h1><p>Địa chỉ: Khu A, Hà Nội</p>
       <p>Điện thoại: 0901234567</p><p>Mã số thuế: 0123456789</p>
       <h2>Giới thiệu công ty</h2><p>Sản xuất cọc bê tông ly tâm</p>
       <footer>info@example.com</footer>'''
    row=profile(html,details['123'])
    assert row['tax_id']=='0123456789' and row['segments']==['spun'] and not row['email']
    assert not profile(html.replace('Sản xuất','Đại lý bán'),details['123'])


def test_resume_only_missing_pages_and_reuse_shared_profile():
    from dev_vn_yellow import YellowPages, CATEGORIES
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from contextlib import closing
    import sqlite3
    now=datetime.now(timezone.utc)
    first=b'<a href="/listings/123/first.html">sponsored</a>'
    next_page=b'<a href="?page=2">2</a>'
    normal=b'<a href="/listings/456/second.html">regular</a>'
    detail='<h1>Example</h1><p>Địa chỉ: ABC</p><p>Tel: 0901234567</p><p>Sản xuất vữa khô</p>'.encode()
    cache={k:(now,first) for k in CATEGORIES}
    cache['491959']=(now,first+next_page)
    cache['profile_123']=(now,detail)
    def connect():
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE provider_usage(operation,provider,status,created_at)')
        db.execute('CREATE TABLE objects(kind,owner,value)')
        import json,hashlib
        for key,(_,body) in cache.items():
            db.execute("INSERT INTO objects VALUES('vn_yellowpages_receive','owner',?)",
                       (json.dumps(dict(channel=key,body_sha256=hashlib.sha256(body).hexdigest(),
                                        http_status=200,usage_id=1)),))
        return closing(db)
    store=SimpleNamespace(connect=connect)
    y=object.__new__(YellowPages)
    y.worker=SimpleNamespace(store=store,clock=lambda:now)
    y.management=store
    y.cached=lambda scope,key,hours:cache.get(key)
    y.local_rows=lambda *_:[]
    attempts=[]
    def fetch(key):
        attempts.append(key)
        cache[key]=(now,{'491959_2':normal,'profile_456':detail}[key])
    y.fetcher=lambda *_:(fetch,attempts)
    scope=dict(country='VN',provider=y.source,categories=list(CATEGORIES))
    for i in range(2):
        rows,stats=y.scan(scope,SimpleNamespace(employee_id='owner'),'local',lambda *_:None)
        assert stats['pages']==4 and stats['pending']==0 and len(rows)==2
        assert rows[0]['categories']==list(CATEGORIES)
    assert attempts==['491959_2','profile_456']


def test_same_tax_different_archives_and_conflicting_tax_on_shared_contacts():
    from verdantrock_leads.lead_collection.vn_yellow import match
    old=dict(enterprise_id='old',profiles=['1188044154'],tax_id='3001778373',name='Ecocen',phone='1')
    assert match(dict(old,profiles=['1187921667'],name='Other'),[old])=='old'
    assert match(dict(old,tax_id='1702114909'),[dict(old,tax_id='1700569788')]) is None
