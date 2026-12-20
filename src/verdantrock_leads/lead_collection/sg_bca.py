"""Bounded BCA directory query and evidence projection."""

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
import json
import re

from ..b2b_sources.acra.adapter import valid_uen
from .acra_datastore_schema import KNOWN_TYPES, json_type, official_base_schema


DATASET_ID = 'd_dcda79be4aded5f9e769b8e23ff69b47'
ENDPOINT = 'https://data.gov.sg/api/action/datastore_search'
FIELDS = ('uen_no', 'workhead', 'grade', 'expiry_date')
DESCRIPTOR_FIELDS = frozenset((*FIELDS, '_id'))
MAXIMUM_RECORDS = 10
MAXIMUM_RESPONSE_BYTES = 262144


@dataclass(frozen=True)
class ContractorRegistration:
    uen_no: str
    workhead: str
    grade: str
    expiry_date: date


@dataclass(frozen=True)
class DirectoryPage:
    records: tuple[ContractorRegistration, ...]
    possibly_truncated: bool
    descriptor_projection_verified: bool = True


class DirectoryProjectionError(ValueError):
    """Finite rejection reason with field shapes and counts, without received values."""

    def __init__(self, code, descriptors, records, *, row=None, row_index=None):
        super().__init__(code)
        observed = {
            field['id']: field for field in descriptors
            if type(field.get('id')) is str and field['id'] in DESCRIPTOR_FIELDS
        }
        self.structure = {
            'descriptor_count': len(descriptors),
            'record_count': len(records),
            'known_descriptors': {
                name: {
                    'declared_type': field['type'] if type(field.get('type')) is str
                    and field['type'] in KNOWN_TYPES else 'absent_or_unrecognized',
                    'type_shape': json_type(field.get('type')),
                }
                for name, field in sorted(observed.items())
            },
            'missing_required_descriptors': sorted(set(FIELDS) - observed.keys()),
            'unknown_descriptor_count': sum(
                type(field.get('id')) is str and field['id'] not in DESCRIPTOR_FIELDS for field in descriptors),
            'invalid_descriptor_id_count': sum(type(field.get('id')) is not str for field in descriptors),
            'descriptor_key_shapes': {
                key: dict(Counter(json_type(field[key]) if key in field else 'absent' for field in descriptors))
                for key in ('id', 'name', 'type')
            },
        }
        if row is not None:
            self.structure['rejected_row'] = {
                'index': row_index,
                'known_field_types': {field: json_type(row[field]) for field in sorted(row.keys() & DESCRIPTOR_FIELDS)},
                'missing_required_fields': sorted(set(FIELDS) - row.keys()),
                'unknown_field_count': len(row.keys() - DESCRIPTOR_FIELDS),
            }


def _require_uen(uen):
    if type(uen) is not str or not uen.isascii() or not valid_uen(uen):
        raise ValueError('bca_invalid_uen')


def request_plan(uen: str) -> dict:
    """Prepare one exact lookup without granting execution rights."""
    _require_uen(uen)
    return dict(method='GET', endpoint=ENDPOINT, parameters=dict(
        resource_id=DATASET_ID, limit=MAXIMUM_RECORDS, offset=0, fields=','.join(FIELDS),
        filters=json.dumps({'uen_no': uen}, separators=(',', ':'))),
        maximum_requests=1, maximum_records=MAXIMUM_RECORDS, maximum_response_bytes=MAXIMUM_RESPONSE_BYTES,
        retries=0, redirects=False, pagination=False, can_execute=False)


def _unique_object(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError('bca_invalid_response')
    return value


def _reject_constant(_):
    raise ValueError('bca_invalid_response')


def directory_result(raw: bytes, *, offset=0, maximum=MAXIMUM_RECORDS) -> dict:
    """Shared envelope checks before applying the particular authorized projection."""
    if type(raw) is not bytes or not 0 < len(raw) <= MAXIMUM_RESPONSE_BYTES:
        raise ValueError('bca_response_limit')
    try:
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except (UnicodeError, ValueError, RecursionError):
        raise ValueError('bca_invalid_response') from None
    if not official_base_schema(value) or value['success'] is not True:
        raise ValueError('bca_invalid_response')
    result = value['result']
    records = result['records']
    if not 1 <= maximum <= 100 or result['resource_id'] != DATASET_ID or len(records) > maximum:
        raise ValueError('bca_response_scope')
    limit = result.get('limit', maximum)
    total = result.get('total')
    if (not max(len(records), 1) <= limit <= maximum or ('offset' in result and
            (type(result['offset']) is not int or result['offset'] != offset)) or
            (total is not None and total < offset + len(records))):
        raise ValueError('bca_response_scope')
    return result


def validate_response(raw: bytes, *, uen: str) -> DirectoryPage:
    """Return dated directory observations, without retaining response metadata."""
    _require_uen(uen)
    result = directory_result(raw)
    records, descriptors = result['records'], result['fields']
    field_names = [descriptor.get('id') for descriptor in descriptors]
    columns = set(FIELDS)
    limit, total = result.get('limit', MAXIMUM_RECORDS), result.get('total')
    if (not records and total in (None, 0) and len(descriptors) == len(columns)
            and all(type(name) is not str for name in field_names)):
        # Zero rows under the published envelope cannot supply business fields.
        # Preserve that observation without guessing how unnamed descriptors map.
        return DirectoryPage((), False, descriptor_projection_verified=False)
    # The official four-column Datastore projection can omit descriptor metadata
    # even with rows. Only its four empty objects are compatible and every row
    # below must still prove the authorized field names and content.
    empty_descriptors = len(descriptors) == len(columns) and all(not item for item in descriptors)
    if not empty_descriptors and any(type(name) is not str for name in field_names):
        raise DirectoryProjectionError('bca_descriptor_id_invalid', descriptors, records)
    returned = set(field_names)
    if not empty_descriptors and len(field_names) != len(returned):
        raise DirectoryProjectionError('bca_descriptor_duplicate', descriptors, records)
    empty_projection = not records and total == 0 and returned <= {'_id'}
    if not empty_descriptors and returned - {'_id'} != columns and not empty_projection:
        raise DirectoryProjectionError('bca_descriptor_scope', descriptors, records)

    projected = []
    seen = set()
    for index, row in enumerate(records):
        if set(row) - {'_id'} != columns:
            raise DirectoryProjectionError('bca_row_scope', descriptors, records, row=row, row_index=index)
        # CKAN may emit the system row number outside the projected descriptors.
        # It is discarded and never substitutes for an approved business key.
        if '_id' in row and (type(row['_id']) is not int or row['_id'] < 1):
            raise DirectoryProjectionError('bca_row_system_id', descriptors, records, row=row, row_index=index)
        if row['uen_no'] != uen:
            raise ValueError('bca_response_scope')
        workhead, grade, expiry = (row[key] for key in ('workhead', 'grade', 'expiry_date'))
        if (type(workhead) is not str or not re.fullmatch(r'[A-Z]{2}[0-9]{2}[A-Z]?', workhead)
                or type(grade) is not str or not re.fullmatch(r'(?:[A-Z][0-9]|Single Grade)', grade)
                or type(expiry) is not str or not re.fullmatch(r'[0-9]{2}/[0-9]{2}/[0-9]{4}', expiry)):
            raise ValueError('bca_record_format')
        try:
            expiry_date = datetime.strptime(expiry, '%d/%m/%Y').date()
        except ValueError:
            raise ValueError('bca_record_format') from None
        observation = ContractorRegistration(uen, workhead, grade, expiry_date)
        if observation in seen:
            raise ValueError('bca_duplicate_record')
        seen.add(observation)
        projected.append(observation)
    # A bounded directory page cannot attest live registration or full history.
    return DirectoryPage(tuple(projected), len(records) == limit or (total is not None and total > len(records)),
                         descriptor_projection_verified=not (empty_projection or empty_descriptors))
