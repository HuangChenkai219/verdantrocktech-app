"""One CR10B directory sample. Company fields live only for local analysis."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
import json
import re

from ..b2b_sources.acra.adapter import valid_uen
from ..enrichment.contacts import normalize_phone
from .contracts import stable_id
from .sg_bca import DATASET_ID, ENDPOINT, MAXIMUM_RECORDS, MAXIMUM_RESPONSE_BYTES, _unique_object, directory_result

WORKHEAD = 'CR10B'
FIELDS = ('company_name', 'uen_no', 'workhead', 'expiry_date', 'building_no', 'street_name',
          'unit_no', 'building_name', 'tel_no')


def request_plan():
    return dict(method='GET', endpoint=ENDPOINT, parameters=dict(
        resource_id=DATASET_ID, limit=MAXIMUM_RECORDS, offset=0, fields=','.join(FIELDS),
        filters=json.dumps({'workhead': WORKHEAD}, separators=(',', ':'))),
        maximum_requests=1, maximum_records=MAXIMUM_RECORDS, maximum_response_bytes=MAXIMUM_RESPONSE_BYTES,
        retries=0, redirects=False, pagination=False, can_execute=False)


@dataclass(frozen=True, repr=False)
class Observation:
    name: str
    uen: str | None
    address: str | None  # BCA directory address, never a plant location
    expiry: date | None
    phones: tuple[str, ...]
    workhead: str = WORKHEAD


@dataclass(frozen=True)
class Sample:
    records: tuple[Observation, ...]
    possibly_truncated: bool
    filter_shape: str


def _observation(row, workhead=WORKHEAD):
    if set(row) - {'_id'} != set(FIELDS):
        raise ValueError('bca_row_scope')
    if '_id' in row and (type(row['_id']) is not int or row['_id'] < 1):
        raise ValueError('bca_row_system_id')
    if row['workhead'] != workhead:
        raise ValueError('bca_workhead_mismatch')
    if any(row[k] is not None and (type(row[k]) is not str or len(row[k]) > 500) for k in FIELDS):
        raise ValueError('bca_record_format')
    data = {k: ' '.join((row[k] or '').split()) for k in FIELDS}
    for key, value in data.items():
        if value.upper() in ('-', 'NA', 'N/A', 'NIL', 'NULL'):
            data[key] = ''
    if not data['company_name']:
        raise ValueError('bca_record_format')
    uen = data['uen_no'].upper()
    try:
        expiry = datetime.strptime(data['expiry_date'], '%d/%m/%Y').date() if data['expiry_date'] else None
    except ValueError:
        expiry = None
    address = ' '.join(filter(None, (data[k] for k in ('building_no', 'street_name', 'unit_no', 'building_name'))))
    # No stripping arbitrary labels from a phone field. Explicit private annotations are excluded.
    phones = set()
    if not re.search(r'private|personal|私人|个人', data['tel_no'], re.I):
        for number in re.split(r'[,;/|]', data['tel_no']):
            phone = normalize_phone(number.strip(), 'SG')
            if phone:
                phones.add(phone)
    return Observation(data['company_name'], uen if uen.isascii() and valid_uen(uen) else None,
                       address if data['street_name'] else None, expiry, tuple(sorted(phones)), workhead)


def _filter_shape(echo, workhead=WORKHEAD):
    """Normalize only unambiguous singleton echoes. Every row must independently match."""
    if echo is None:
        return 'absent'
    shape = ''
    if isinstance(echo, str):
        try:
            echo = json.loads(echo, object_pairs_hook=_unique_object)
        except (ValueError, RecursionError):
            raise ValueError('bca_filter_encoding') from None
        shape = 'json_'
    if isinstance(echo, list) and len(echo) == 1:
        echo = echo[0]
        shape += 'list_'
    if echo == {'workhead': workhead}:
        return shape + 'scalar'
    if echo == {'workhead': [workhead]}:
        return shape + 'single_value_list'
    raise ValueError('bca_filter_mismatch')


def parse(raw):
    return project(directory_result(raw))


def project(result, *, workhead=WORKHEAD, maximum=MAXIMUM_RECORDS):
    descriptors, records = result['fields'], result['records']
    names = [field.get('id') for field in descriptors]
    if not (len(names) == len(FIELDS) and all(not field for field in descriptors)):
        if (any(type(name) is not str for name in names) or len(set(names)) != len(names)
                or set(names) - {'_id'} != set(FIELDS)):
            raise ValueError('bca_descriptor_scope')
    shape = _filter_shape(result.get('filters'), workhead)
    return Sample(tuple(_observation(row, workhead) for row in records), len(records) == result.get('limit', maximum)
                  or result.get('total', 0) > len(records), shape)


def metrics(sample, today, baseline):
    """Only compare against a complete, permitted set of formal SG enterprise IDs."""
    names = defaultdict(set)
    for row in sample.records:
        if row.uen:
            names[row.name.casefold()].add(row.uen)
    companies, contactable, current, profiles = set(), set(), set(), set()
    for row in sample.records:
        same = names[row.name.casefold()]
        uen = row.uen or (next(iter(same)) if len(same) == 1 else None)
        key = stable_id('registered_entity', 'SG-ACRA', uen) if uen else 'name:' + row.name.casefold()
        companies.add(key)
        if not row.phones or (not row.uen and len(same) > 1):
            continue
        contactable.add(key)
        if row.expiry and row.expiry >= today:
            current.add(key)
        if row.address:
            profiles.add(key)
    comparable = baseline is not None and not any(key.startswith('name:') for key in contactable)
    return dict(rows=len(sample.records), companies=len(companies), contactable=len(contactable),
                phone_coverage_pct=round(100 * len(contactable) / len(companies), 2) if companies else None,
                unexpired_contactable=len(current), directory_profiles=len(profiles),
                net_new_contactable_candidates=len(contactable - baseline) if comparable else None,
                baseline_formal_companies=len(baseline) if baseline is not None else None,
                actual_business_verified=False, verified_four_field_leads=0,
                filter_shape=sample.filter_shape, possibly_truncated=sample.possibly_truncated)
