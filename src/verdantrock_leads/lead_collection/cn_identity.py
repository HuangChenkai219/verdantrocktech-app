"""Conservative matching for mainland company records, independent of source and storage."""
import re
import unicodedata

from ..cleaning import normalize_match_text
from ..enrichment.contacts import parse_email, parse_phone
from .contracts import stable_id


# GB 32100-2015. A valid checksum is supporting identity evidence, not registry verification.
_ALPHABET = '0123456789ABCDEFGHJKLMNPQRTUWXY'
_WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)
_EXCLUDED = re.compile(
    r'私人|私用|个人|联系人|负责人|法定代表人|法人代表|法人(?:联系)?电话|联络员|监管|监督|举报|投诉|政府|住建局|住建厅|建设局|主管部门|传真|fax|private|personal',
    re.I,
)
_BUSINESS = r'企业|公司|办公(?:室)?|总机|调度(?:室)?|销售(?:部)?|厂部|客服'
_SEPARATORS = re.compile(r'[,、/|\n\r]+|;(?!ext=)|(?<=[0-9])\s+(?=[\u3400-\u9fff]{1,14}:|fax)', re.I)
_EXTENSION = re.compile(r'\s*(?:;ext=|ext\.?|x|转(?:分机)?|分机)\s*:?\s*([0-9]{1,8})$', re.I)


def _text(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return unicodedata.normalize('NFKC', str(value or '')).strip()


def credit_code(value):
    """Return the normalized 18-character USCC or an empty string for an unusable value."""
    code = re.sub(r'\s+', '', _text(value)).upper()
    if (len(code) != 18 or code[0] == '0' or not code[2:8].isdigit()
            or any(c not in _ALPHABET for c in code)):
        return ''
    total = sum(_ALPHABET.index(c) * weight for c, weight in zip(code[:17], _WEIGHTS))
    return code if _ALPHABET[-total % 31] == code[-1] else ''


def _name(value):
    # Keep the group, company form and any branch or geographic qualifiers.
    return normalize_match_text(_text(value)).replace(' ', '')


def identity(name, uscc=''):
    code = credit_code(uscc)
    return stable_id('CN', 'uscc', code) if code else stable_id('CN', 'company', _name(name))


def _number(text, area):
    extension = ''
    suffix = _EXTENSION.search(text)
    if suffix:
        extension = suffix[1]
        text = text[:suffix.start()]
    elif suffix := re.fullmatch(r'(0[0-9 .-]{9,16}[0-9])-([0-9]{1,6})', text):
        text, extension = suffix.groups()
    digits = re.sub(r'[ .-]', '', text)
    if not re.fullmatch(r'\+?[0-9]+', digits):
        return ''
    if digits.startswith(('+', '00')):
        if not digits.startswith(('+86', '0086')):
            return ''
        digits = digits.removeprefix('+86').removeprefix('0086')
    elif digits.startswith('86') and len(digits) >= 12:
        digits = digits[2:]
    if len(digits) in (7, 8):
        if not area:
            return ''
        digits = area + digits
    candidate = '+86' + digits.removeprefix('0')
    result = parse_phone(candidate + (';ext=' + extension if extension else ''), 'CN')
    if not result.plan_valid or not result.normalized:
        return ''
    return result.normalized + (';ext=' + result.extension if result.extension else '')


def phones(raw, area_code=''):
    """Read a business phone cell. Local subscribers need explicit, trusted area context."""
    area = _text(area_code).removeprefix('0')
    if not re.fullmatch(r'(?:10|2[0-9]|[3-9][0-9]{2})', area):
        area = ''
    text = re.sub(r'[–—－‐‑]', '-', _text(raw))
    text = re.sub(r'\((\+?[0-9]{1,4})\)', r'\1', text)
    text = re.sub(r'\((?:' + _BUSINESS + r')(?:电话)?\)', '', text)
    text = re.sub(r'\(((?:转|分机)\s*:?\s*[0-9]+)\)', r'\1', text)
    values = []
    excluded = False
    for field in _SEPARATORS.split(text):
        if _EXCLUDED.search(field):
            excluded = True
        elif re.match(r'\s*(?:' + _BUSINESS + r')', field):
            excluded = False
        # An excluded heading may govern several numbers separated only by commas.
        if excluded:
            continue
        field = re.sub(r'^(?:[\u3400-\u9fff\s:]+|(?:tel|phone|office)\s*:?\s*)', '', field, flags=re.I).strip()
        if not field:
            continue
        number = _number(field, area)
        if number:
            values.append(number)
        else:
            # Spaces within a formatted subscriber are not separators unless the full cell failed.
            pieces = re.split(r'\s+(?=\+?(?:[0-9]{7,}|0[0-9]{2,3}[- ][0-9]{7,}|1[3-9]\d \d{4} \d{4}))', field)
            if len(pieces) > 1:
                values.extend(number for part in pieces if (number := _number(part, area)))
    return list(dict.fromkeys(values))


def _sites(row):
    values = [row.get('address'), *(row.get('sites') or [])]
    sites = set()
    for value in values:
        address = re.sub(r'[\s,。]+', '', _text(value))
        if len(address) >= 8 and re.search(r'路|街|巷|号|栋|地块|村|组|园|基地|工业区', address):
            sites.add(address)
    return sites


def _corroborated(row, old):
    if _sites(row) & _sites(old):
        return True
    def numbers(record):
        return {v for raw in [record.get('phone'), *(record.get('phones') or [])] for v in phones(raw)}
    if numbers(row) & numbers(old):
        return True
    email = parse_email(row.get('email') or '').normalized
    other = parse_email(old.get('email') or '').normalized
    return bool(email and other and email.casefold() == other.casefold())


def match(row, previous):
    """Match a unique USCC, or require an exact legal name plus a separate business fact."""
    name = _name(row.get('name'))
    code = credit_code(row.get('uscc'))
    by_code, same, corroborated = set(), set(), set()
    for old in previous:
        if old.get('country_code', 'CN') != 'CN':
            continue
        old_code = credit_code(old.get('uscc'))
        if code and old_code:
            if code == old_code:
                by_code.add(old['enterprise_id'])
            continue
        if not name or name != _name(old.get('name')):
            continue
        same.add(old['enterprise_id'])
        if _corroborated(row, old):
            corroborated.add(old['enterprise_id'])
    if by_code:
        return next(iter(by_code)) if len(by_code) == 1 else 'review'
    if same:
        return next(iter(corroborated)) if len(corroborated) == 1 else 'review'
    return None
