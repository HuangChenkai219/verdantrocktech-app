"""SG-CONTACT-ACCESS-01. Footer-only structural probe, never authorize data pages."""
from datetime import datetime, timedelta
from hashlib import sha256
import json
from uuid import UUID

import pyarrow.parquet as pq

from ..multi_source.overture_controlled import TrialError
from ..multi_source.overture_controlled.local_locator import official_places_url
from ..multi_source.overture_controlled.parquet import RangeFile, WORKER_FOOTER_RANGE_BYTES
from ..lead_collection.contracts import fingerprint, stable_id
from .contracts import CONTACT_FOOTER_OPERATION, OvertureRangeAuthorization, TaskSpec, WorkerError, task_hash

OPERATION = UUID(CONTACT_FOOTER_OPERATION)
SIZE = 732_082_173
BODY = 1_636_000
FOOTER = 'cf7ebdf127b2d2c7790ec5f08e082387cff5c842ecfa9fc6292b5cb3437c0be7'
GROUPS = (161, 162, 163, 164, 166, 167, 172, 173, 174, 175)
STEP = WORKER_FOOTER_RANGE_BYTES
RANGES = (None, (0, 3), (SIZE-8, SIZE-1), *(
    (start, min(start+STEP, SIZE-8)-1) for start in range(SIZE-BODY+4, SIZE-8, STEP)
))


def validate_decision(d):
    from dev_sg_overture_review import SINGAPORE_ASSET, _scope
    if (d.operation_id != OPERATION or d.scope != _scope(SINGAPORE_ASSET, d.scope.received_at)
            or d.scope.expected_size != SIZE or d.scope.release != '2026-11-18.0'
            or not official_places_url(d.scope.official_url, d.scope.release)
            or not d.scope.official_url.endswith('/part-00012-70fa83f2-eb35-577f-aac3-b8fa98a46297-c000.zstd.parquet')
            or d.limits.max_requests != len(RANGES) or d.limits.max_bytes != BODY
            or d.max_range_bytes != STEP or d.limits.profile != 'sg_overture_range_v1'
            or d.excluded_footer_statistics != 'transient_structure_only'
            or d.unreviewed_footer_metadata != 'transient_ignore' or d.sealed_plan
            or d.commit_complete_groups or d.resume_execution_id or d.batch_group_index is not None):
        raise WorkerError('authorization_scope')


def check_range(index, requested):
    if not 0 <= index < len(RANGES) or (None if requested is None else tuple(requested)) != RANGES[index]:
        raise TrialError('range_invalid')


def validate_history(decision, evidence, actor):
    """Check the original structural-only permission, never renew it on review."""
    from dev_sg_overture_review import OvertureMapPermission, PlacesLimits, _permission
    validate_decision(decision)
    permission = OvertureMapPermission.model_validate(evidence['permission'])
    grant = permission.grant
    original = _permission(decision.scope.model_copy(update={'received_at': grant.reviewed_at}), actor)
    if (evidence['execution'] != decision.review_payload() or permission != original
            or not decision.contact_footer_etag or decision.scope.received_at != decision.issued_at
            or decision.limits.max_records != 1 or decision.places_limits != PlacesLimits(max_records=1)
            or decision.source_daily_requests != 24 or decision.transport_policy or decision.compact_projection):
        raise WorkerError('authorization_scope')
    if (not grant.reviewed_at <= decision.issued_at < decision.valid_until <= grant.expires_at
            or decision.valid_until > decision.issued_at + timedelta(minutes=5)):
        raise WorkerError('authorization_expired')


def verify_pending_range(con, decision, run, steps, usage, calls):
    """Verify the historical interval and every reservation, including the unacknowledged send."""
    from .overture_range import HEAD_OPERATION, OPERATION as RANGE_OPERATION, PREFIX, INDUSTRIES
    auth = PREFIX + str(OPERATION)
    row = con.execute('SELECT grant_json,revoked FROM worker_authorizations WHERE id=?',(auth,)).fetchone()
    if not row or row['revoked']:
        raise WorkerError('authorization_revoked' if row else 'authorization_missing')
    grant = OvertureRangeAuthorization.model_validate_json(row['grant_json'])
    spec = TaskSpec.model_validate_json(run['spec_json'])
    digest = fingerprint(decision.review_payload())
    receipt = json.loads(run['receipt_json'])
    if (run['id'] != stable_id(PREFIX,decision.worker_authority,str(OPERATION),'execution')
            or run['authorization_id'] != auth or grant.authorization_id != auth or grant.synthetic
            or grant.actor != str(decision.owner_id) or grant.authority_id != decision.worker_authority
            or grant.scope_hash != run['scope_hash'] or task_hash(spec) != grant.scope_hash
            or spec.overture_scope_sha256 != digest or grant.license_version != digest
            or spec.scope.purposes != ['place_discovery'] or spec.scope.industries != INDUSTRIES
            or run['trigger_kind'] != 'manual' or spec.limits != decision.limits
            or grant.pinned_version != decision.scope.scope_hash or run['source_version'] != grant.pinned_version
            or grant.maximum_requests != len(RANGES) or grant.maximum_requests_per_run != len(RANGES)
            or grant.maximum_requests_per_day != decision.source_daily_requests
            or steps['places-etag'].get('etag') != decision.contact_footer_etag
            or receipt['execution_id'] != run['id'] or receipt['authorization_id'] != auth
            or receipt['scope_hash'] != grant.scope_hash or receipt['synthetic'] is not False
            or receipt['actual_requests'] != len(usage) or receipt['processed_records'] != 0):
        raise WorkerError('authorization_scope')
    start = datetime.fromisoformat(run['started_at'])
    end = datetime.fromisoformat(run['ended_at'])
    if (grant.valid_from != decision.issued_at or grant.valid_until != decision.valid_until
            or not grant.valid_from <= start <= end < grant.valid_until):
        raise WorkerError('authorization_expired')
    url_key = sha256(decision.scope.official_url.encode()).hexdigest()
    for index, (item, call) in enumerate(zip(usage, calls, strict=True)):
        check_range(index, call['requested_range'])
        interval = RANGES[index]
        expected = interval[1]-interval[0]+1 if interval else 0
        if (call['url_key'] != url_key or call['credit'] != expected
                or call['operation'] != (RANGE_OPERATION if interval else HEAD_OPERATION)
                or call['status']=='ok' and (call['received'] != expected
                    or call['http_status'] != (206 if interval else 200))):
            raise WorkerError('unsafe_resume')
        if (not start <= datetime.fromisoformat(item['created_at']) <= end
                or not start.timestamp() <= item['scheduled_at'] <= end.timestamp()):
            raise WorkerError('authorization_expired')
    # A receive counter cannot establish bytes on the wire after a reset.
    return dict(unknown_usage_id=usage[-1]['id'], transfer_bytes=None, outcome='UNKNOWN')


def describe(stream, metadata, groups):
    # Reuse historical intersecting groups under the identical footer fingerprint.
    # No statistics, page values, schema annotations or arbitrary metadata are read.
    result = []
    pointers = {'sources.list.element.'+key for key in ('property','dataset','license')}
    for index in groups:
        group = metadata.row_group(index)
        paths = [group.column(i).path_in_schema for i in range(group.num_columns)]
        contacts = {p for p in paths if p.split('.')[0] in ('phones','emails')}
        if (not pointers.issubset(paths) or {p.split('.')[0] for p in contacts} != {'phones','emails'}
                or len(paths) != len(set(paths))):
            raise TrialError('schema_incompatible')
        def ranges(fields):
            return stream.group_plan(metadata, index, physical_columns=fields)[3]
        chunks = {}
        for path in sorted(pointers | contacts):
            intervals = stream.group_plan(metadata, index, physical_columns={path})[2]
            if len(intervals) != 1:
                raise TrialError('schema_incompatible')
            start, end = intervals[0]
            chunks[path] = {'offset': start, 'compressed_bytes': end-start}
        costs = {}
        for label, fields in [('sources', pointers), ('contacts', contacts),
                              ('phones', {p for p in contacts if p.startswith('phones.')}),
                              ('emails', {p for p in contacts if p.startswith('emails.')})]:
            plan = ranges(fields)
            costs[label] = dict(requests=len(plan), bytes=sum(b-a for a,b in plan))
        result.append(dict(group=index, chunks=chunks, estimates=costs))
    return result


def inspect_footer(http, scope, expected):
    if scope.etag != expected or scope.expected_size != SIZE:
        raise TrialError('asset_changed')
    http.campaign.expected_footer_sha256 = FOOTER
    with RangeFile(http, scope.transport_asset) as stream:
        if http.campaign.observed_footer_sha256 != FOOTER or stream.footer_start != SIZE-BODY+4:
            raise TrialError('asset_changed')
        with pq.ParquetFile(stream, pre_buffer=False, memory_map=False, buffer_size=0,
                            thrift_string_size_limit=4*1024**2, thrift_container_size_limit=100_000) as reader:
            output = describe(stream, reader.metadata, GROUPS)
        if stream.intervals != stream.header_intervals:
            raise TrialError('range_invalid')
    return output
