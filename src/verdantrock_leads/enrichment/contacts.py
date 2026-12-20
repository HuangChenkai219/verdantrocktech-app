"""Offline contact candidates. Syntax never proves ownership or reachability."""
from dataclasses import dataclass, field, replace
from email.errors import HeaderParseError
from email.headerregistry import Address
import re
from typing import Callable, Literal

import idna
import phonenumbers

from .extractor import Page

BUSINESS_PREFIXES={'info','sales','contact','enquiry','enquiries','inquiry','inquiries','office','admin','general','support','marketing','commercial','hello','export','business'}

# Consume the whole token, including malformed characters. Never turn the tail of
# a personal address into an apparently valid role mailbox.
_EMAIL_TOKEN = re.compile(r'''(?<![^\s<>,;:"“”()，；：。])[^\s<>,;:"“”()，；：。@]+@[^\s<>,;:"“”()，；：。]+''')
_PHONE_LABEL = re.compile(r'(?:\b(?:tel|telephone|phone|office|sales)\b|电话(?:总机)?)'
                          r'(?:\s+(?:no|number))?[\s.:：-]*$', re.I)
_EXTENSION = r'(?:;ext=|ext(?:ension)?\.?\s*:?|x|分机)\s*([0-9]{1,8})'
_PHONE_TOKEN = re.compile(
    r'(?<![\w+])(?:\+?[0-9]|\([0-9])[0-9 ().-]{4,40}[0-9](?:\s*' + _EXTENSION + r')?(?!\w)', re.I)
_EXT_SUFFIX = re.compile(r'\s*' + _EXTENSION + r'\Z', re.I)


@dataclass(frozen=True)
class ContactParse:
    """In-memory result. Never serialize raw or excluded values into proposal notes."""
    field: Literal['phone', 'email']
    raw: str = field(repr=False)
    normalized: str | None = field(default=None, repr=False)
    status: Literal['parsed', 'needs_context', 'invalid'] = 'parsed'
    reason: str | None = None
    extension: str | None = field(default=None, repr=False)
    number_type_hint: str | None = None
    plan_valid: bool | None = None
    length_possible: bool | None = None
    business_prefix: bool = False
    domain_matches: bool = False
    dns_verified: bool = False
    reachable: bool | None = None
    source_url: str = field(default='', repr=False)
    page_id: str = ''
    content_sha256: str = ''
    method: str = ''
    locator: str = ''

    @property
    def candidate(self) -> str | None:
        if self.field == 'phone':
            return self.normalized
        if self.normalized and self.business_prefix and self.domain_matches:
            # Existing public email field uses lowercase; retain local case in the parse.
            return self.normalized.lower()
        return None


def _domain(value: str) -> str:
    domain = idna.encode(value.lower(), strict=True, std3_rules=True).decode('ascii')
    if not re.fullmatch(r'.+\.(?:[a-z]{2,63}|xn--[a-z0-9-]+)', domain):
        raise ValueError('invalid_domain')
    return domain


def parse_email(value: str, host: str = '') -> ContactParse:
    """Parse a single bare mailbox. Domain checks are IDNA-only, never DNS."""
    if not isinstance(value, str) or len(value) > 254 or value.count('@') != 1:
        return ContactParse('email', value, status='invalid', reason='invalid_email')
    local, domain = value.split('@')
    if not re.fullmatch(r"[a-zA-Z0-9.!#$%&'*+/=?^_\x60{|}~-]{1,64}", local):
        return ContactParse('email', value, status='invalid', reason='invalid_local_part')
    try:
        domain = _domain(domain)
    except (ValueError, UnicodeError):
        return ContactParse('email', value, status='invalid', reason='invalid_domain')
    normalized = local + '@' + domain
    try:
        if len(normalized) > 254 or Address(addr_spec=normalized).addr_spec != normalized:
            raise ValueError('invalid_email')
    except (ValueError, HeaderParseError):
        return ContactParse('email', value, status='invalid', reason='invalid_email')
    try:
        same_domain = bool(host) and domain == _domain(host.lower().removeprefix('www.'))
    except (ValueError, UnicodeError):
        same_domain = False
    role = (local.lower().partition('+')[0] in BUSINESS_PREFIXES
            and bool(re.fullmatch(r'[A-Za-z0-9._%+-]+', local)))
    reason = 'non_role_mailbox' if not role else 'domain_unconfirmed' if not same_domain else None
    return ContactParse('email', value, normalized, reason=reason,
                        business_prefix=role, domain_matches=same_domain)


def valid_email(value: str, host: str) -> bool:
    return parse_email(value, host).candidate is not None


def parse_phone(value: str, country: str | None = None) -> ContactParse:
    """Apply local numbering metadata after the existing context and syntax gates."""
    def invalid(reason, *, length=None, valid=None):
        return ContactParse('phone', value, status='invalid', reason=reason,
                            length_possible=length, plan_valid=valid)

    if not isinstance(value, str) or len(value) > 60 or not value or not value.isprintable():
        return invalid('invalid_phone')
    raw = value.strip()
    ext = _EXT_SUFFIX.search(raw)
    if ext:
        raw = raw[:ext.start()].rstrip()
    if not re.fullmatch(r'\+?(?:[0-9]|\([0-9]+\))(?:[ .-]?(?:[0-9]|\([0-9]+\)))*', raw):
        return invalid('invalid_phone_syntax')
    compact = re.sub(r'[ ().-]', '', raw)
    region = (country or '').upper()
    if compact.startswith('00'):
        compact = '+' + compact[2:]
    elif not compact.startswith('+'):
        if region == 'SG':
            compact = '+' + compact if len(compact) == 10 and compact.startswith('65') else '+65' + compact
        elif region == 'MY' and compact.startswith('0'):
            compact = '+60' + compact[1:]
        else:
            return ContactParse('phone', value, status='needs_context', reason='country_context_required')
    if not re.fullmatch(r'\+[1-9][0-9]{7,14}', compact):
        return invalid('invalid_e164_shape', length=False, valid=False)
    if region == 'MY' and not re.fullmatch(r'\+60[0-9]{8,10}', compact):
        return invalid('invalid_my_format')
    try:
        number = phonenumbers.parse(compact, None)
    except phonenumbers.NumberParseException:
        return invalid('invalid_international_number', length=False, valid=False)
    possible = phonenumbers.is_possible_number(number)
    valid = phonenumbers.is_valid_number(number)
    kind = phonenumbers.number_type(number)
    hint = None if kind == phonenumbers.PhoneNumberType.UNKNOWN else phonenumbers.PhoneNumberType.to_string(kind).lower()
    result = ContactParse('phone', value, extension=ext[1] if ext else None,
                          length_possible=possible, plan_valid=valid, number_type_hint=hint)
    # Retain the project's narrower SG screening scope even for valid service numbers.
    if number.country_code == 65:
        if len(compact) != 11:
            return replace(result, status='invalid', reason='invalid_sg_length')
        if compact[3] not in '3689':
            return replace(result, status='invalid', reason='unsupported_sg_prefix')
    if not possible:
        return replace(result, status='invalid', reason='impossible_number_length')
    if not valid:
        # MY historically emits shape-only observations. Never mark them as plan-verified.
        if region == 'MY' and number.country_code == 60:
            return replace(result, normalized=compact, reason='invalid_numbering_plan')
        return replace(result, status='invalid', reason='invalid_numbering_plan')
    return replace(result, normalized=phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164))


def normalize_phone(value: str, country: str | None) -> str | None:
    return parse_phone(value, country).normalized


def _raw_contacts(page: Page):
    for link in page.contact_links:
        if link.startswith('mailto:'):
            yield 'email', link[7:].split('?')[0]
        elif link.startswith('tel:'):
            yield 'phone', link[4:]
    for org in page.organizations:
        points = org.get('contactPoint', [])
        for obj in [org, *(points if isinstance(points, list) else [points])]:
            if not isinstance(obj, dict):
                continue
            if isinstance(obj.get('email'), str):
                yield 'email', obj['email'].removeprefix('mailto:')
            if isinstance(obj.get('telephone'), str):
                yield 'phone', obj['telephone']
    for line in page.text.splitlines():
        if '@' in line:
            for token in _EMAIL_TOKEN.finditer(line):
                yield 'email', token[0].removesuffix('.')
        if re.search(r'\b(?:personal|private)\b|私人|个人', line, re.I):
            continue
        for token in _PHONE_TOKEN.finditer(line):
            if not _PHONE_LABEL.search(line, max(0, token.start()-40), token.start()):
                continue
            raw = token[0]
            # Do not silently lose a malformed extension and accept its base number.
            suffix = re.match(r'\s*(?:;ext=|ext(?:ension)?\b|x\b|分机).{0,32}', line[token.end():], re.I)
            if suffix:
                raw += suffix[0]
            yield 'phone', raw


def extract_contacts(page: Page, host: str, country: str, *,
                     on_parse: Callable[[ContactParse], None] | None = None) -> dict:
    accepted = {'phone': set(), 'email': set()}
    for kind, raw in _raw_contacts(page):
        parsed = parse_email(raw, host) if kind == 'email' else parse_phone(raw, country)
        if on_parse:
            on_parse(replace(parsed, source_url=page.url))
        if parsed.candidate:
            accepted[kind].add(parsed.candidate)
    return {'email': sorted(accepted['email'])[:5], 'phone': sorted(accepted['phone'])[:5],
            'validation': 'syntax_and_official_domain_only', 'delivery_verified': False, 'domain_dns_verified': False}
