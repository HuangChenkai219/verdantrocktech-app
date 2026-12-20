"""Synthetic identity checks for provincial directories. No DB or external requests."""
import pytest

from verdantrock_leads.lead_collection.vn_provincial_match import match


def test_formatted_tax_outranks_same_name_and_shared_phone():
    incoming = dict(name='Công ty TNHH Ví Dụ', tax_id='0123456789-001', phone='0901234567')
    prior = [dict(enterprise_id='parent', name='Công ty TNHH Ví Dụ', tax_id='0123456789'),
             dict(enterprise_id='similar', name='Công ty TNHH Ví Dụ', phone='0901234567'),
             dict(enterprise_id='branch', name='Chi nhánh Ví Dụ', tax_id='0123456789001')]
    assert match(incoming, iter(prior)) == 'branch'
    assert match(incoming, [prior[0]]) is None
    assert match(incoming, prior + [dict(prior[2], enterprise_id='other')]) == 'review'


def test_different_tax_never_merges_despite_identical_contact_and_address():
    old = dict(enterprise_id='old', name='Công ty CP Vật Liệu', tax_id='0123456789',
               website='shared.example', phone='+84901234567', address='22 Đường Ví Dụ, Sơn La')
    assert match(dict(old, tax_id='9876543210'), [old]) is None
    assert match(dict(old, name='Công ty CP Vật Liệu Sơn La', tax_id=''), [old]) is None


@pytest.mark.parametrize(('short', 'expanded'), [
    ('Cty TNHH ĐTXD và TM Ví Dụ', 'Công Ty Trách nhiệm hữu hạn Đầu tư Xây dựng và Thương mại Ví Dụ'),
    ('CTCP VLXD Ví Dụ', 'Công ty Cổ phần Vật liệu Xây dựng Ví Dụ'),
    ('CT TNHH SX VLXD Ví Dụ', 'Công Ty TNHH Sản xuất Vật liệu XD Ví Dụ'),
])
def test_expanded_name_needs_an_independent_contact(short, expanded):
    old = dict(enterprise_id='old', name=expanded, phone='+84901234567')
    assert match(dict(name=short), [old]) == 'review'
    assert match(dict(name=short, phone='0901 234 567'), [old]) == 'old'


def test_explicit_alias_can_be_on_either_side_no_generic_word_reorder():
    a = dict(enterprise_id='original', name='Công Ty CP Tư Vấn Xây Dựng Ví Dụ', email='INFO@example.org')
    b = dict(enterprise_id='second', name='Công Ty CP Xây Dựng Tư Vấn Ví Dụ', email='info@example.org')
    assert match(a, [b]) is None
    known = dict(a, aliases=[b['name']])
    assert match(known, [b]) == 'second'
    assert match(b, [known]) == 'original'
    assert match(dict(b, email=''), [known]) == 'review'


@pytest.mark.parametrize('address', ['Bản Mẫu, Sơn La', 'Bản 2, Sơn La', 'Tổ 1, Phường Ví Dụ', 'Sơn La'])
def test_village_or_website_is_not_corroboration(address):
    old = dict(enterprise_id='old', name='Công ty TNHH Ví Dụ', website='same.example', address=address)
    assert match(dict(old), [old]) == 'review'


def test_exact_numbered_premises_and_crossed_evidence():
    old = dict(enterprise_id='old', name='Công ty TNHH Ví Dụ', address='34 Ngõ 28, Tô Hiệu, Sơn La')
    new = dict(name='Cty TNHH Ví Dụ', address='34 ngo 28 To Hieu Son La', phone='0901234567')
    assert match(new, [old]) == 'old'
    assert match(dict(new, address='36 Ngõ 28, Tô Hiệu, Sơn La'), [old]) == 'review'
    other = dict(old, enterprise_id='second', address='', phone='+84901234567')
    assert match(new, [old, other]) == 'review'


def test_placeholders_and_pending_links_cannot_bind_companies():
    old = dict(enterprise_id='old', name='Công ty TNHH Ví Dụ', phone='-', tax_id='0000000000')
    assert match(dict(name='Công ty CP Khác', tax_id='0000000000'), [old]) is None
    assert match(dict(old), [old]) == 'review'
    old.update(phone='+84901234567', tax_id='0123456789')
    assert match(dict(name=old['name'], pending_link={'tax_id':'0123456789'}), [old]) == 'review'
