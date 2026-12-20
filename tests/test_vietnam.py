"""Vietnam discovery, provenance and four-field admission without external requests."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))


def test_local_policy_is_separate_and_manual():
    import dev_vietnam_review as vn
    now=datetime.now(timezone.utc)
    grant=vn.policy({'owner':'fixture'},'r1',now)
    assert grant['country']=='VN' and grant['provider']=='vn_materials'
    assert datetime.fromisoformat(grant['valid_until'])==now+timedelta(days=90)
    assert (grant['retention_days'],grant['daily'],grant['interval'])==(30,180,3)
    assert not any(grant[k] for k in ('cost','export','automatic','crm','marketing'))

def test_directory_links_cannot_leave_the_approved_product():
    from dev_vietnam import endpoint
    from verdantrock_leads.worker.contracts import WorkerError
    assert 'nhomnganh_id=104' in endpoint('asem')
    for bad in ['https://unrelated.invalid/','file:///C:/x','../abc']:
        with pytest.raises(WorkerError):
            endpoint(bad)


def test_neighbor_categories_and_paging_stay_on_the_official_directory():
    from dev_vietnam import directory_pages,channel_of,endpoint
    pages=['asem_'+str(n)+'_1' for n in (216,256,71,102,12)]
    assert directory_pages('asem',pages)==pages
    assert all(channel_of(endpoint(k))==k for k in pages)
    assert directory_pages('asem_71_1',pages+['asem_71_3','asem_71_2'])==['asem_71_2','asem_71_3']
    assert not channel_of('https://example.com/Business.aspx?nhomnganh_id=71')

def card(name,business,phone='',mail=''):
    return f'<a class="BuzTitle" href="Business.aspx?Biz_id=280">{name}</a><p><b>Địa chỉ:</b> 1 Đường A, Hà Nội<br><b>Tel:</b>{phone}<br><b>Fax:</b>0912345678<br><b>Email:</b>{mail}<br><b>Lĩnh vực hoạt động:</b><br>{business}<b>Cập nhật:</b>2020</p>'


def test_telephone_or_email_and_independent_cards():
    from verdantrock_leads.lead_collection.vietnam import parse_asem
    raw=(card('Công ty Alfa','Sản xuất cọc bê tông ly tâm PHC','(84-28) 38221234')+
         card('Công ty Beta','Sản xuất vữa khô trộn sẵn',mail='sales@example.vn')+
         card('Công ty Gamma','Sản xuất xi măng')+
         card('Công ty Delta','Phân phối xi măng',mail='channel@example.vn')+
         '<footer>Tel: 0912345678</footer>').encode()
    rows,info=parse_asem(raw,'https://asemconnectvietnam.gov.vn/Business.aspx')
    assert info['records']==4 and len(rows)==2
    assert rows[0]['segments']==['spun'] and rows[0]['phone']=='+842838221234' and not rows[0]['email']
    assert rows[1]['segments']==['mortar'] and rows[1]['email']=='sales@example.vn' and not rows[1]['phone']


def test_normalized_legal_names_and_multisector_union():
    from verdantrock_leads.lead_collection.vietnam import parse_asem,merge
    rows,_=parse_asem((card('Công ty cổ phần Sông A','Sản xuất bê tông tươi','0912345678')+
                     card('Công ty CP Sông A','Sản xuất cấu kiện bê tông đúc sẵn',mail='a@example.vn')+
                     card('Công ty CP Sông B','Thi công khoan phụt vữa xi măng','0912345678')).encode(),'https://asemconnectvietnam.gov.vn/Business.aspx')
    result=merge(rows)
    assert len(result)==2 and result[0]['phone'] and result[0]['email']
    assert set(result[0]['segments'])=={'mix','precast'} and result[1]['segments']==['project']

def test_shared_area_multiple_local_numbers_and_no_fax():
    from verdantrock_leads.lead_collection.vietnam import telephone
    assert telephone('(84-28) 38221234-38225678-38229999-')=='+842838221234'
    assert telephone('(84-273) 6251018-6251019')=='+842736251018'
    assert telephone('0912.345.678 - 0912.456.789')=='+84912345678'
    assert not telephone('Fax: 0912.345.678')
    assert not telephone('Private: 0912.345.678')
    assert not telephone('(84-28) 1234-555')

def test_provincial_rows_do_not_borrow_contact_or_manufacturer():
    from verdantrock_leads.lead_collection.vn_notices import heading_rows, table_rows
    lines=[(26,480,'Công ty TNHH Bê Tông ABC: Địa chỉ: 12 Bến Lức, Tây Ninh, Số điện thoại liên lạc: 0912 345 678, cập nhật tháng 12/2026'),
           (88,462,'Cọc bê tông ly tâm ứng lực trước PHC'),(404,450,'Công ty TNHH Bê Tông ABC'),
           (26,300,'Cửa hàng Vật Liệu, ĐC: 32 Tây Ninh, ĐT: 0987 654 321'),
           (88,250,'Xi măng PCB40'),(402,230,'Công ty Khác'),
           (26,210,'CTY TNHH KIM TEST, địa chỉ: 18 Hùng Vương, SĐT: 0912345678'),
           (88,198,'Vữa khô trộn sẵn chống thấm'),(404,175,'Công ty TNHH Kim Test')]
    rows=heading_rows(lines,'source#page=26')
    assert len(rows)==2 and rows[0]['segments']==['spun'] and rows[1]['segments']==['mortar']
    assert len({r['enterprise_id'] for r in rows})==2
    cols=[(46,403,'Bê tông thương phẩm'),(200,408,'Công ty TNHH Tây Ninh.'),
          (200,402,'(CCN Thạnh Lợi, tỉnh Tây Ninh - 0912345678 - 0987654321)')]
    assert table_rows(cols,'source#page=96')[0]['company_type']=='商品混凝土'


def test_same_company_across_months_provinces_and_product_lines():
    from verdantrock_leads.lead_collection.vietnam import merge
    from verdantrock_leads.lead_collection.vn_notices import heading_rows
    pages=[('CTY CP','An Giang','Cọc bê tông ly tâm PHC','2026-12'),
           ('Công ty cổ phần','Tây Ninh','Vữa khô trộn sẵn','2026-07'),
           ('Công ty CP','An Giang','Vữa khô trộn sẵn','2026-11')]
    rows=[]
    for prefix,province,product,month in pages:
        rows.extend(heading_rows([(26,430,f'{prefix} ABC Concrete, Địa chỉ: 12 Đường A, {province}, ĐT: 0912345678'),
                                  (88,415,product),(404,413,'Công ty CP ABC Concrete')],month+'#page=1'))
    merged=merge(rows)
    assert len(merged)==1 and len(merged[0]['sources'])==3
    assert set(merged[0]['segments'])=={'spun','mortar'}
