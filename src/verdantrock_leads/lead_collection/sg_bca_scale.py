"""Exact BCA workheads, stable offsets and evidence-based supplier screening."""
from dataclasses import replace
import json
import re

from . import sg_bca_bulk as bulk
from .sg_bca import directory_result

CATEGORIES = {
    'SY01B': 'Ready-Mixed Concrete',
    'CR10A': 'Automated Precast Concrete Production',
    'SB(PC)': 'Pre-cast Structural Element Fabrication',
    'SY01C': 'Other Basic Construction Materials',
}
PAGE_SIZE = 100
MAX_ROWS = 1000
DAY_LIMIT = 200
INTERVAL_SECONDS = 3
# SY01C includes steel, timber and other non-target suppliers. Never infer a
# manufacturing process from the name, or admit a general contractor alone.
PRODUCT = re.compile(r'\b(?:CEMENT(?:S|ITIOUS)?|CEMENT GROUTING|SOIL STABILI[ZS]ATION|'
                     r'DRY MIX MORTAR|SPUN PILES?|PRECAST CONCRETE|CONCRETE PRODUCTS|'
                     r'CONCRETE PIPES?|READY ?MIX(?:ED)? CONCRETE|CONCRETE PILES?)\b')
EXCLUDE = re.compile(r'\b(?:ENGINEERING|CONSTRUCTION|CONTRACTORS?|TRADING|DISTRIBUTORS?|SUPPLIERS?|MACHINERY|EQUIPMENT|TOOLS|'
                     r'REPAIR[S]?|SERVICES|PUMPING|TRANSPORT|LOGISTICS|REINFORCEMENT)\b')


def eligible(row, today):
    if row.workhead not in CATEGORIES:
        return False
    if row.workhead != 'SY01C':
        return True
    name = re.sub('[^A-Z0-9]+', ' ', row.name.upper())
    return bool(PRODUCT.search(name) and not EXCLUDE.search(name))


def parts(cursor):
    try:
        code, first, size = cursor.split(':')
        offset, limit = int(first), int(size)
    except (ValueError, AttributeError):
        raise ValueError('bca_response_scope') from None
    if (code not in CATEGORIES or cursor != f'{code}:{offset}:{limit}'
            or offset < 0 or offset % PAGE_SIZE or not 1 <= limit <= PAGE_SIZE
            or offset+limit > MAX_ROWS):
        raise ValueError('bca_response_scope')
    return code, offset, limit


def plan(cursor):
    code, offset, limit = parts(cursor)
    query = bulk.request_plan()
    query['parameters'].update(offset=offset, limit=limit, sort='_id asc',
        filters=json.dumps(dict(workhead=code), separators=(',', ':')))
    query['maximum_records'] = limit
    return query


def parse(raw, cursor):
    code, offset, limit = parts(cursor)
    result = directory_result(raw, offset=offset, maximum=limit)
    if result.get('limit', limit) != limit:
        raise ValueError('bca_response_scope')
    if not result['records'] and not result['fields'] and result.get('total') == 0:
        return bulk.Sample((), False, bulk._filter_shape(result.get('filters'), code))
    sample = bulk.project(result, workhead=code, maximum=limit)
    total = result.get('total')
    if len(sample.records) < limit and total is not None and total > offset+len(sample.records):
        raise ValueError('bca_response_scope')
    return replace(sample, possibly_truncated=len(sample.records)==limit and
                   (total is None or total > offset+len(sample.records)))
