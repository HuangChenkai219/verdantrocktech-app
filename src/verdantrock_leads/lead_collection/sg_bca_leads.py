"""Bounded CR10B pages and company evidence. Registration does not attest plant operation."""
from collections import defaultdict
from dataclasses import replace

from ..b2b_sources.models import FieldFact
from ..cleaning import normalize_match_text
from . import sg_bca_bulk as bulk
from .contracts import stable_id, fingerprint
from .formal_leads import AdmissionEvidence, AdmissionField
from .sg_bca import directory_result, DATASET_ID, MAXIMUM_RECORDS

MAX_ROWS = 50
OFFSETS = range(0, MAX_ROWS, MAXIMUM_RECORDS)
SOURCE = f'https://data.gov.sg/datasets/{DATASET_ID}/view'
CATEGORY = 'CR10B · Precast Concrete Production (BCA registration)'


def plan(offset):
    if type(offset) is not int or offset not in OFFSETS:
        raise ValueError('bca_response_scope')
    request = bulk.request_plan()
    request['parameters'].update(offset=offset, sort='_id asc')
    return request


def parse(raw, offset):
    plan(offset)
    result = directory_result(raw, offset=offset)
    sample = bulk.project(result)
    total = result.get('total')
    full = len(sample.records) == MAXIMUM_RECORDS
    if not full and total is not None and total > offset + len(sample.records):
        raise ValueError('bca_response_scope')
    return replace(sample, possibly_truncated=full and (total is None or total > offset+len(sample.records)))


def enterprise_id(uen):
    return stable_id('registered_entity', 'SG-ACRA', uen)


def observation_id(record):
    if record.uen:
        return enterprise_id(record.uen)
    return stable_id('named_entity','SG-BCA',normalize_match_text(record.name))


def grouped(records):
    names = defaultdict(set)
    for record in records:
        if record.uen:
            names[normalize_match_text(record.name)].add(record.uen)
    groups = defaultdict(list)
    for record in records:
        name = normalize_match_text(record.name)
        if not name:
            raise ValueError('bca_record_format')
        matches = names[name]
        uen = record.uen or (next(iter(matches)) if len(matches) == 1 else None)
        if not uen and len(matches) > 1:
            record = replace(record, phones=())
        groups[enterprise_id(uen) if uen else observation_id(record)].append(record)
    return groups


def stats(records, day, formal, pool, *, existing_names=(), partial=False):
    groups = grouped(records)
    known = set(formal or ()) | set(pool or ())
    hints = set(existing_names)
    contactable, complete, unexpired, ambiguous = set(), set(), set(), set()
    for identity, observations in groups.items():
        names = {normalize_match_text(row.name) for row in observations}
        if identity not in known and (names & hints or len(names)!=1):
            ambiguous.add(identity)
        for row in observations:
            if row.phones:
                contactable.add(identity)
                if row.address:
                    complete.add(identity)
                    if row.expiry and row.expiry >= day:
                        unexpired.add(identity)
    new = contactable - known
    comparable = not partial and formal is not None and pool is not None and not (new & ambiguous)
    return dict(rows=len(records), companies=len(groups), contactable=len(contactable),
        phone_coverage_pct=round(100*len(contactable)/len(groups), 2) if groups else None,
        four_fields=len(complete), unexpired_four_fields=len(unexpired),
        matched_existing=len(groups.keys() & known), ambiguous_contactable=len(new & ambiguous),
        formal_matches=len(groups.keys() & formal) if formal is not None else None,
        pool_matches=len(groups.keys() & pool) if pool is not None else None,
        net_new_contactable=len(new) if comparable else None,
        net_new_four_fields=len(new & complete) if comparable else None,
        net_new_unexpired_four_fields=len(new & unexpired) if comparable else None,
        production_verified=False, phone_reachability_verified=False)


def admission(row, permission, received, deadline):
    """Build the same evidence used by FormalLeadService, never a destination grant."""
    if not normalize_match_text(row.name):
        return None
    identity = observation_id(row)
    fields = []
    def add(kind, key, value):
        fact = FieldFact(value=value, source_url=SOURCE, observed_at=received, source_field=key,
                         evidence_kind='registry', public_business_contact=kind == 'business_contact')
        fields.append(AdmissionField(field=kind, source_provider='sg_bca',
            evidence_id=stable_id('sg_bca', identity, permission, kind, value), permission_id=permission,
            expires_at=deadline, fact=fact, address_type='registered_address' if kind == 'address' else None))
    if row.workhead == bulk.WORKHEAD:
        add('company_type', 'workhead', CATEGORY)
    else:
        from .sg_bca_scale import CATEGORIES
        add('company_type', 'workhead', f'{row.workhead} · {CATEGORIES[row.workhead]} (BCA · {row.expiry})')
    if row.address:
        add('address', 'building_no,street_name,unit_no,building_name', row.address)
    for phone in row.phones[:28]:
        add('business_contact', 'tel_no', phone)
    return AdmissionEvidence(enterprise_id=identity, country_code='SG', uen=row.uen or '', name=row.name,
        dataset_ids=[DATASET_ID], source_revision=fingerprint(dict(permission=permission, name=row.name,
            fields=[f.revision for f in fields])), identity_confirmed=True, commercial_relevance=True,
        identity_conflict=False, qualification_fields=fields)
