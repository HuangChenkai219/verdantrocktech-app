"""Synthetic CN directory rows, without database or network access."""
import pytest

from verdantrock_leads.lead_collection.cn_identity import credit_code, identity, match, phones


CODE_A = '91445300MA0000000F'
CODE_B = '91440800MA0000000B'
NAME = '云浮市示例建材（集团）有限公司'


def test_code_normalization_and_check_digit():
    assert credit_code('９１４４５３００ ma0000000f') == CODE_A
    assert credit_code('91350100M000100Y43') == '91350100M000100Y43'
    for malformed in (None, '', CODE_A[:-1], CODE_A[:-1]+'B', CODE_A+'F', '0'*18, '91445300MA000000OF'):
        assert credit_code(malformed) == ''
    assert identity(NAME, CODE_A) == identity('变更后的名称', CODE_A)
    assert identity(NAME, CODE_A) != identity(NAME, CODE_B)
    assert identity(NAME, '未填写') == identity('云浮市示例建材(集团) 有限公司')


@pytest.mark.parametrize(('raw','area','expected'), [
    ('0766-8123456', '', ['+867668123456']),
    ('（0759） 8123456', '', ['+867598123456']),
    ('8123456', '', []),
    ('8123456', '0766', ['+867668123456']),
    ('8123456.0', '', []),
    (8123456.0, '0759', ['+867598123456']),
    ('8123456', '759', ['+867598123456']),
    ('136 0000 0001', '0766', ['+8613600000001']),
    ('（+86）13800138000', '', ['+8613800138000']),
    ('0086-759-8123456', '', ['+867598123456']),
    ('+86 (0)766 8123456', '', ['+867668123456']),
    ('0759-8123456转123', '', ['+867598123456;ext=123']),
    ('0766-8123456-801', '', ['+867668123456;ext=801']),
    ('+867668123456;ext=801', '', ['+867668123456;ext=801']),
    ('办公电话：０７６６－８１２３４５６，8123457 / 13800138000\n13800138000',
     '0766', ['+867668123456', '+867668123457', '+8613800138000']),
    ('联系电话：13800138000 13900139000', '', ['+8613800138000', '+8613900139000']),
    ('企业电话：0759-8123456，监督电话：0759-8123457', '0759', ['+867598123456']),
    ('负责人电话：13800138000；企业电话：0759-8123456', '', ['+867598123456']),
    ('企业联系电话（办公）：0759-8123456 传真：0759-8123457', '', ['+867598123456']),
    ('0766-8123456（调度）', '', ['+867668123456']),
    ('0766-8123456（分机806）', '', ['+867668123456;ext=806']),
    ('联系人：李先生，13800138000；公司电话：0759-8123456', '', ['+867598123456']),
    ('监管电话：0759-8123456，8123457', '0759', []),
    ('住房和城乡建设局：0759-8123456', '0759', []),
    ('0759-8123456 139 1234 5678', '', ['+867598123456', '+8613912345678']),
    ('手机：13800138000；传真：0759-8123456', '', ['+8613800138000']),
    ('联系人：李先生 13800138000', '0766', []),
    ('私人手机：13800138000', '', []),
    ('住建局监管电话：0759-8123456', '', []),
    ('+65 6123 4567', '0766', []),
    ('12345；138****8000；待核实', '0759', []),
    ('138001380001', '0766', []),
    ('91445300MA0000000F', '0759', []),
])
def test_business_phones(raw,area,expected):
    assert phones(raw,area)==expected


def test_same_uscc_across_separate_stations_and_renames():
    old=dict(enterprise_id='old', name=NAME+'一厂', uscc=CODE_A, address='云浮市示范路18号')
    row=dict(name=NAME+'二厂', uscc=CODE_A, address='云浮市建设路1号')
    assert match(row,iter([old]))=='old'
    assert match(row,[old,dict(old,enterprise_id='another')])=='review'
    assert match(dict(row,uscc=''),[old]) is None


def test_different_companies_do_not_merge_on_common_contact_or_location():
    old=dict(enterprise_id='first',name=NAME,address='广东省云浮市示范街11号',
             phone='0766-8123456',website='group.example',uscc=CODE_A)
    assert match(dict(old,uscc=CODE_B),[old]) is None
    for other_name in ('云浮市示例建材有限公司','云浮市示例建材一厂',NAME+'湛江分公司',NAME+'子公司'):
        assert match(dict(old,name=other_name,uscc=''),[old]) is None


def test_missing_code_needs_exact_name_and_corroboration():
    old=dict(enterprise_id='old',name=NAME,phone='+867668123456',phones=['+867598123456'],
             sites=['广东省湛江市工业路16号'],address='广东省云浮市工厂路18号')
    current=dict(name='云浮市示例建材(集团)有限公司')
    assert match(current,[old])=='review'
    assert match(dict(current,address='广东省云浮市工厂路18号'),[old])=='old'
    assert match(dict(current,address='广东省湛江市工业路１６号'),[old])=='old'
    assert match(dict(current,address='广东省云浮市工厂路1-8号'),[old])=='review'
    assert match(dict(current,phone='0759-8123456'),[old])=='old'
    assert match(dict(current,phone='0766-8123456',uscc=CODE_A), [old])=='old'
    assert match(dict(current,phone='0766-8123456'), [old,dict(old,enterprise_id='other')])=='review'
    assert match(dict(current,address='云浮市'),[dict(old,address='云浮市')])=='review'
    assert match(dict(current,phone='-'),[dict(old,phone='-')])=='review'


def test_ambiguous_contacts_and_cross_country_rows():
    site='广东省云浮市工厂路18号'
    old=dict(enterprise_id='first',name=NAME,email='Info@example.org',address=site)
    other=dict(enterprise_id='second',name=NAME,phone='+867668123456')
    assert match(dict(name=NAME,email='info@example.org'),[old])=='first'
    assert match(dict(name=NAME,phone='0766-8123456',address=site),[old,other])=='review'
    assert match(dict(name=NAME,address=site),[dict(old,country_code='VN')]) is None
    assert match(dict(name=NAME,uscc=CODE_A),[dict(old,country_code='SG',uscc=CODE_A)]) is None
    assert match(dict(name=NAME,uscc=CODE_A,phone='0766-8123456'),[dict(old,uscc=CODE_A),other])=='first'
