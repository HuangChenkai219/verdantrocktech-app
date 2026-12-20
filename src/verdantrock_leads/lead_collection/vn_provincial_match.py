"""Conservative cross-source identity matching for Vietnamese provincial records."""
import re

from .vietnam import fold, mailbox, telephone
from .vn_yellow import legal_name as _legal_name, match as _match, tax_number


def legal_name(value):
    """Retain entity form and locality suffixes when expanding common abbreviations."""
    name = re.sub(r'^ct (?=tnhh |cp |co phan )', 'cty ', fold(value))
    name = re.sub(r'\bvat lieu (?:xay dung|xd)\b', 'vlxd', name)
    return _legal_name(name)


def _names(row):
    # Only explicit, already verified aliases. Never sort tokens or infer an alias by proximity.
    values = [row.get('name'), *(row.get('aliases') or [])]
    return {key for value in values if value and (key := legal_name(value))}


def _evidence(row):
    address = fold(row.get('address') or '')
    # Locality-only addresses, including numbered villages and wards, are often shared.
    numbered = re.match(r'^(?:(?:so(?: nha)?|lo|thua dat so) )?[a-z]?\d+[a-z]? \S+ ', address)
    return dict(phone=telephone(row.get('phone') or ''), email=mailbox((row.get('email') or '').casefold()),
                address=address if numbered else '')


def match(row, previous):
    """Return an existing enterprise ID, 'review' for ambiguity, or None for a new identity."""
    tax = tax_number(row.get('tax_id') or '')
    names = _names(row)
    primary = legal_name(row.get('name') or '')

    def candidates():
        for old in previous:
            old_tax = tax_number(old.get('tax_id') or '')
            if tax and old_tax:
                # Keep all 13 digits of a branch ID. A conflicting ID rules out this candidate.
                if tax == old_tax:
                    yield dict(enterprise_id=old['enterprise_id'], tax_id=old_tax)
            elif not names.isdisjoint(_names(old)):
                # Align a verified alias for comparison only, preserving the stored legal name.
                yield dict(enterprise_id=old['enterprise_id'], name=primary, tax_id=old_tax, **_evidence(old))

    return _match(dict(name=primary, tax_id=tax, **_evidence(row)), candidates())
