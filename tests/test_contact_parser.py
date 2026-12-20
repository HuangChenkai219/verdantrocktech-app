"""Offline SG contact parsing only. All identifiers and pages are constructed."""
from hashlib import sha256
import socket

import pytest

from verdantrock_leads.enrichment import contacts
from verdantrock_leads.enrichment.extractor import Page
from verdantrock_leads.enrichment.offline_html import parse_offline_html


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def reject(*args, **kwargs):
        pytest.fail('contact extraction must not use DNS or sockets')
    for name in ('getaddrinfo', 'gethostbyname', 'gethostbyaddr', 'create_connection', 'socket'):
        monkeypatch.setattr(socket, name, reject)


@pytest.mark.parametrize('raw,country,expected,hint,extension', [
    ('6123 4567', 'SG', '+6561234567', 'fixed_line', None),
    ('+65 8123-4567', '', '+6581234567', 'mobile', None),
    ('91234567', 'sg', '+6591234567', 'mobile', None),
    ('0065 6123 4567 ext. 004', None, '+6561234567', 'fixed_line', '004'),
    ('+65-6123-4567;ext=15', 'SG', '+6561234567', 'fixed_line', '15'),
    ('+1 (202) 555-0123', 'SG', '+12025550123', 'fixed_line_or_mobile', None),
    ('+44 20 7123 4567', None, '+442071234567', 'fixed_line', None),
    ('03-2222 3333', 'MY', '+60322223333', 'fixed_line', None),
    ('3100 0000', 'SG', '+6531000000', 'voip', None),
])
def test_phone_formats(raw,country,expected,hint,extension):
    item = contacts.parse_phone(raw, country)
    assert (item.raw, item.normalized, item.extension) == (raw, expected, extension)
    assert item.status == 'parsed' and item.number_type_hint == hint
    assert item.length_possible is True and item.plan_valid is True
    assert item.reachable is None
    assert contacts.normalize_phone(raw,country) == expected


def test_my_existing_shape_is_not_proof_of_valid_numbering_plan():
    item = contacts.parse_phone('03-1111 2222', 'MY')
    assert item.normalized == '+60311112222'
    assert item.length_possible is True and item.plan_valid is False
    assert item.number_type_hint is None and item.reachable is None
    assert item.reason == 'invalid_numbering_plan'


@pytest.mark.parametrize('raw,possible', [
    ('80000000', True), ('30000000', True), ('+65 1234 5678', True),
    ('6123456', False), ('612345678', False), ('+99912345678', False),
])
def test_phone_plan_failure_does_not_create_sg_contact(raw,possible):
    item = contacts.parse_phone(raw, 'SG')
    assert item.raw == raw and item.status == 'invalid'
    assert item.length_possible is possible and item.plan_valid is False
    assert item.candidate is None and item.reason and item.reachable is None
    assert contacts.normalize_phone(raw, 'SG') is None


def test_sg_scope_does_not_expand_for_valid_nonstandard_numbers():
    item = contacts.parse_phone('+65 1800 123 4567', 'SG')
    assert item.plan_valid is True and item.number_type_hint == 'toll_free'
    assert item.candidate is None and item.reason == 'invalid_sg_length'


def test_sg_contact_plan_and_evidence_stay_separate():
    body = b'<p>Office: 8000 0000</p><p>Office: 6123 4567 ext. 004</p>'
    result = parse_offline_html('https://alpha.test/contact', body, country='SG', page_id='fixture')
    assert [o.value for o in result.observations if o.field == 'phone'] == ['+6561234567']
    bad, good = result.contact_parses
    assert bad.raw == '8000 0000' and bad.plan_valid is False and bad.locator
    assert good.raw == '6123 4567 ext. 004' and good.extension == '004'
    assert good.plan_valid is True and good.reachable is None
    for item in (good, bad):
        assert item.page_id == 'fixture' and item.source_url == 'https://alpha.test/contact'
        assert item.content_sha256 == sha256(body).hexdigest()


@pytest.mark.parametrize('raw,country', [
    ('6123 4567', ''), ('61234567', None), ('61234567','UNKNOWN'),
    ('+65 1234 5678','SG'), ('+65 6123 456','SG'), ('+65 6123 45678','SG'),
    ('+65 (6123 4567','SG'), ('+65 61234567abc','SG'), ('+65 61234567 ext. invalid','SG'),
    ('+65 61234567\n81234567','SG'), ('+00 61234567','SG'),
])
def test_phone_rejections(raw,country):
    item = contacts.parse_phone(raw,country)
    assert item.raw == raw and item.normalized is None and item.reason
    assert item.status == ('needs_context' if raw.startswith('6123') else 'invalid')
    assert contacts.normalize_phone(raw,country) is None


@pytest.mark.parametrize('value,host,normalized,allowed', [
    ('Sales@ALPHA.TEST','WWW.Alpha.test','Sales@alpha.test',True),
    ('info@bücher.test','www.xn--bcher-kva.test','info@xn--bcher-kva.test',True),
    ('INFO@xn--bcher-kva.test','bücher.test','INFO@xn--bcher-kva.test',True),
    ('alex@alpha.test','alpha.test','alex@alpha.test',False),
    ('sales@other.test','alpha.test','sales@other.test',False),
])
def test_email_format_is_separate_from_acceptance(value,host,normalized,allowed):
    result = contacts.parse_email(value,host)
    assert result.raw == value and result.normalized == normalized
    assert result.status == 'parsed' and result.reachable is None
    assert result.dns_verified is False
    assert contacts.valid_email(value,host) is allowed


@pytest.mark.parametrize('value', [
    'sales..office@alpha.test', 'sales@alpha..test', 'sales@-alpha.test',
    'sales@alpha-.test', 'sales@alpha_test.org', 'sales@localhost', 'sales@alpha.test.',
    'sales@alpha.test\n', 'a'*65+'@alpha.test', 'a b@alpha.test','sales@@alpha.test',
    'sales@xn--.test','sales@alpha.test;private@alpha.test',
])
def test_email_bad_input(value):
    result = contacts.parse_email(value,'alpha.test')
    assert result.raw == value and result.status == 'invalid' and result.reason
    assert result.normalized is None and not contacts.valid_email(value,'alpha.test')


def test_offline_sources_extension_and_rejections():
    body = '''<p>Office: 6123 4567 ext. 003</p>
        <p>Sales@BÜCHER.test</p><a href="mailto:info@bücher.test?subject=private">Email</a>
        <script type="application/ld+json">{"@type":"Organization","telephone":"9123-4567",
        "email":"info@-bad.test"}</script>'''.encode()
    result = parse_offline_html('https://xn--bcher-kva.test/contact',body,country='SG',page_id='p')
    facts = {(item.field,item.value) for item in result.observations}
    assert ('phone','+6561234567') in facts and ('phone','+6591234567') in facts
    assert ('email','sales@xn--bcher-kva.test') in facts
    assert ('email','info@xn--bcher-kva.test') in facts
    details = {x.raw:x for x in result.contact_parses}
    assert details['6123 4567 ext. 003'].extension == '003'
    assert details['9123-4567'].method == 'jsonld'
    assert details['info@-bad.test'].reason and ('email','info@-bad.test') not in facts
    assert details['info@bücher.test'].method == 'html_contact_link'
    for x in details.values():
        assert x.source_url == result.page.url and x.page_id == 'p'
        assert x.content_sha256 == sha256(body).hexdigest() and x.locator
    assert 'private' not in str(details.keys())
    assert all('info@-bad.test' not in x.proposal_notes() for x in result.observations)


def test_no_substring_or_unlabelled_phone():
    page=Page('https://alpha.test',text='alex!sales@alpha.test info@alpha.test_bad\nRef: 6123 4567')
    values=contacts.extract_contacts(page,'alpha.test','SG')
    assert values['email']==[] and values['phone']==[]
    assert not values['domain_dns_verified'] and not values['delivery_verified']


def test_labeled_numbers_do_not_include_reference_or_broken_extension():
    page = Page('https://alpha.test', text='Sales order 61234567\nOffice: 62223333 ext. invalid\n电话：6333 4444 分机 01')
    assert contacts.extract_contacts(page,'alpha.test','SG')['phone'] == ['+6563334444']


def test_legacy_output_stays_bounded_and_keeps_no_private_values():
    page = Page('https://alpha.test', contact_links=['mailto:alex@alpha.test'] +
                [f'tel:6123456{i}' for i in range(7)])
    observed = []
    values = contacts.extract_contacts(page,'alpha.test','SG',on_parse=observed.append)
    assert len(values['phone']) == 5 and values['email'] == []
    assert observed[0].source_url == page.url and observed[0].reason == 'non_role_mailbox'
    assert 'alex@' not in repr(observed) and 'alex@' not in str(values)


def test_offline_extension_on_tel_link_no_invented_country():
    body=b'<a href="tel:61234567;ext=023">Office</a>'
    result = parse_offline_html('https://alpha.test/',body,country='')
    assert not [x for x in result.observations if x.field=='phone']
    assert result.contact_parses[0].status == 'needs_context'
    scoped = parse_offline_html('https://alpha.test/',body,country='SG')
    parsed = scoped.contact_parses[0]
    assert parsed.extension == '023' and parsed.raw == '61234567;ext=023'
    assert parsed.method=='html_contact_link' and parsed.normalized=='+6561234567'
