"""Offline provincial fixtures. No access to the normal workspace."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))


def test_restricted_public_routes():
    from dev_vn_provincial import Provincial
    from verdantrock_leads.worker.contracts import WorkerError
    from verdantrock_leads.lead_collection.router import CountrySourceRouter
    provider=object.__new__(Provincial)
    assert provider.endpoint('registration_143').endswith('du-lieu-ve-dang-ky-doanh-nghiep?page=143')
    for key in ['https://example.com','registration_0','registration_1&page=2','registration_10000','foreign_1']:
        with pytest.raises(WorkerError):
            provider.endpoint(key)
    assert 'production_4' in CountrySourceRouter.plan_vietnam(Path('config'),country_code='VN',provider='vn_provincial')


def test_reviewed_rows_preserve_source_and_never_promote_pending_links():
    from verdantrock_leads.lead_collection.vn_provincial import reviewed
    sample=dict(group='SL',id='S99',screen='candidate',name='Công ty ABC',address='Số 5, Đà Nẵng',
                address_kind='名录所列生产地点',business='商品混凝土',phone_vn='0901234567',tax_id='',
                note='Production entry',source_url='https://data.sonla.gov.vn/detail_data/a',
                phone_url='https://data.sonla.gov.vn/detail_data/b')
    assert reviewed(dict(sample,screen='review',pending_link=dict(phone_vn='0901234567'))) is None
    assert reviewed(dict(sample,group='YP')) is None
    assert reviewed(dict(sample,business='经销')) is None
    row=reviewed(sample)
    assert row['address_type']=='生产地址' and row['phone'] and not row['tax_id']
    assert row['field_sources']['phone']==sample['phone_url']


def test_page_checks_target_not_reference_standard_and_duplicate_notices():
    from verdantrock_leads.lead_collection.vn_provincial import parse_table, disclosures
    head=['STT','Số ký hiệu vb tiếp nhânj','Ngày tháng năm vb tiếp nhận','Cơ quan','Tên tổ chức cá nhân công bố',
          'Địa chỉ','Xã phường','Thông tin liên hệ','Tên sản phẩm hàng hoá dịch vụ môi trường','Tiêu chuẩn']
    one=['71','05/TB','18/7/2025','Sở','Công ty TNHH Example','Số 12, Phố A','xã B','0901234567',
         'HỖN HỢP BÊ TÔNG TRỘN SẴN','TCVN']
    other=['73','04/TB',*one[2:8],'Ống nhựa HDPE','Bê tông trộn sẵn']
    body=('<table>'+''.join('<tr>'+''.join('<td>'+v+'</td>' for v in row)+'</tr>'
                            for row in [head,one,['72',*one[1:]],other])+'</table>').encode()
    rows=parse_table(body,'conformity',8)
    with pytest.raises(ValueError):
        parse_table(body,'conformity',7)
    valid,excluded,duplicate,review=disclosures([(r,'https://data.sonla.gov.vn/detail_data/test?page=8') for r in rows])
    assert len(valid)==1 and (excluded,duplicate,review)==(1,1,0)
    assert valid[0]['segments']==['mix'] and valid[0]['address_type']=='企业联系地址'


def test_transposed_enterprise_table_requires_exact_identity_and_registered_activity():
    from verdantrock_leads.lead_collection.vn_provincial import registration,registered_producers
    phone=registration(['1','2','3','5500000001','Công ty TNHH Phúc','Lô A, Khu B','0901234567'],'phone',contact=True)
    reg=dict(name='Công ty TNHH Phúc',address='Lô A, Khu B',phone='',email='',tax_id='5500000001',
             source='register',business='2395:Sản xuất bê tông và các sản phẩm từ xi măng')
    assert not registered_producers([reg,dict(phone,name='Công ty TNHH Phúc X')])
    assert not registered_producers([reg,dict(phone,tax_id='5500000002')])
    assert not registered_producers([dict(reg,business='2395'),phone])
    assert not registered_producers([dict(reg,business='Bán buôn xi măng'),phone])
    row,=registered_producers([reg,phone])
    assert row['address_type']=='注册地址' and row['field_sources']['phone']=='phone'
    assert row['company_type']=='混凝土及水泥制品生产'


def test_only_numbered_address_or_tax_corroborates_declaration():
    from verdantrock_leads.lead_collection.vn_provincial import join_register
    row=dict(address='Số 04, Tiểu khu 20, xã Mai Sơn',name='Công ty TNHH VLXD A',sources=['notice'],tax_id='')
    other=dict(name='Công ty TNHH VLXD A',address='Số 04, tiểu khu 20, thị trấn A, huyện Mai Sơn',tax_id='1234567890',
               phone='',email='',source='register')
    assert join_register(row,[other])['tax_id']=='1234567890'
    assert not join_register(dict(row,address='Bản Búng Lay, Mai Sơn'),[other])['tax_id']
    assert not join_register(row,[dict(other,name='Công ty TNHH VLXD A Sơn La')])['tax_id']
    assert not join_register(row,[dict(other,address='Số 04, tiểu khu 20, huyện Khác')])['tax_id']
