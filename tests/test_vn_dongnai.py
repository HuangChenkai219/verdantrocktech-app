"""Synthetic price-table rows. No network, customer data, or PDF fixture files."""
import pytest


HEADER = 'Tiêu chuẩn kỹ thuật Quy cách Nhà sản xuất Xuất xứ Điều kiện thương mại Vận chuyển Ghi chú'
PRODUCT = 'Grout - Vữa tự chảy không co ngót'
LINE = ('124 Sơn ' + PRODUCT + ' Ba\no 20Kg Công ty CP Ví Dụ Việt Nam Tại Kho bên bán '
        '0901234567 - 0987654321 11, Đường A, Phường B, Đồng Nai 120.000 125.000')
SOURCE = 'https://example.invalid/notice.pdf'


def test_grout_inside_paint_section_across_two_price_zones():
    from verdantrock_leads.lead_collection.vn_dongnai import project
    rows, stats = project([(1, HEADER+' '+LINE), (3, HEADER+' '+LINE.replace('0987654321', '0987654322'))], SOURCE)
    assert len(rows) == 1 and stats['duplicates'] == 1 and stats['records'] == 2
    row = rows[0]
    assert row['name'] == 'Công ty CP Ví Dụ'
    assert row['phone'] == '+84901234567' and row['email'] == ''
    assert row['address'] == '11, Đường A, Phường B, Đồng Nai'
    assert row['address_type'] == '公告备注地址'
    assert row['field_sources']['phone'] == SOURCE+'#page=1'
    assert '电话取自运输栏' in row['attribution']
    assert row['segments'] == ['mortar']
    assert row['sources'] == [SOURCE+'#page=1', SOURCE+'#page=3']


@pytest.mark.parametrize('text', [
    LINE,
    HEADER+' Đơn vị báo giá '+LINE,
    HEADER+' '+LINE.replace('Công ty CP', 'Nhà phân phối Công ty CP'),
    HEADER+' '+LINE.replace(PRODUCT,'Bột bả ngoại thất'),
    HEADER+' '+LINE.replace('0901234567 - 0987654321', ''),
    HEADER+' '+LINE.replace('11, Đường A, Phường B, Đồng Nai',''),
    HEADER+' '+LINE.split('Công ty')[0]+' 125 Sơn Nước trắng '+LINE.split('20Kg')[1],
])
def test_exclude_neighboring_manufacturer_or_incomplete_evidence(text):
    from verdantrock_leads.lead_collection.vn_dongnai import project
    assert project([(1,text)],SOURCE)[0] == []
