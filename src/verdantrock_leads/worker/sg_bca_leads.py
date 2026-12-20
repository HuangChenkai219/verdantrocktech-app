"""Standing, manually directed SG BCA registration collection with DPAPI projections."""
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

from ..b2b_sources.acra.pinned_csv_evidence import _protect, _unprotect
from ..b2b_sources.models import RightsGrant
from ..lead_collection.acra_capture_host import checked_path
from ..lead_collection import sg_bca_leads as leads, sg_bca_bulk as bulk
from ..lead_collection import sg_bca_scale as scale
from ..lead_collection import sg_multisource as multi
from ..lead_collection.contracts import fingerprint, stable_id
from . import dev_standing as dev, sg_bca as bca
from .acra_standing import _latest
from .contracts import SG_BCA_PROVIDER, WorkerError
from .sg_bca_bulk import BulkLookup, PRODUCT, Ticket

KIND = 'dev_bca_lead_revision'
ACTION = 'dev_bca_lead_review'
PARSER = 'sg_bca_lead.v1'
STEP = 'bca-leads.v1'
INTERVAL = timedelta(days=30)
SCALE_KIND = 'sg_bca_scale_revision'
SCALE_ACTION = 'sg_bca_scale_review'
SCALE_PARSER = 'sg_bca_scale.v1'
SCALE_OPERATION = 'bca_scale_page'
MULTI_KIND = 'sg_multisource_revision'
MULTI_ACTION = 'sg_multisource_review'
MULTI_PARSER = 'sg_bca_multi.v1'


def policy(binding, revision, now, end, parent=None):
    if binding['profile'] != 'DEV_LOCAL' or not now < end <= now + timedelta(days=90):
        raise WorkerError('authorization_scope')
    rights = RightsGrant(provider_id=SG_BCA_PROVIDER, product_id=PRODUCT, dataset_id=bca.DATASET_ID,
        contract_reference=dev.POLICY + ' | BCA Listing of Registered Contractors, public company fields',
        license_url=bca.LICENCE, countries=['SG'], identity_kinds=['legal_entity'],
        fields=['company_name','address','industry_category','phone'], commercial_internal='permitted',
        b2b_prospecting='permitted', retention='permitted', restricted_for_marketing=True,
        retention_note='CN local DPAPI projections only, 30 days maximum, no private contacts or onward transfer',
        crm_storage='denied', csv_export='denied', reviewer=binding['owner'], reviewed_at=now, expires_at=end)
    return dict(policy=dev.POLICY, binding=binding, parent=parent, revision=str(UUID(str(revision))),
        issued_at=now.isoformat(), valid_until=end.isoformat(), revoked=False, automatic=False,
        grant=rights.model_dump(mode='json'), projection=leads.plan(0), offsets=list(leads.OFFSETS),
        parser=PARSER, source=leads.SOURCE, actions=['acquire','retain','read','analyze','associate',
        'formal_preview'], association='only_if_both_permitted', maximum_cost_microusd=0,
        product_daily_requests=5, max_rows=50, retention_days=30, raw=False, formal_write=False)


def scale_policy(original, revision, issued):
    if original['revoked'] or original['parser'] != PARSER:
        raise WorkerError('authorization_scope')
    cycle(original, issued)
    value = policy(original['binding'], revision, issued, datetime.fromisoformat(original['valid_until']),
                   original['parent'])
    value.pop('offsets')
    value.update(legacy_revision=original['revision'], parser=SCALE_PARSER, categories=dict(scale.CATEGORIES),
                 projection=scale.plan('SY01B:0:100'), product_daily_requests=scale.DAY_LIMIT,
                 max_rows=scale.MAX_ROWS, page_size=scale.PAGE_SIZE, interval_seconds=scale.INTERVAL_SECONDS,
                 eligibility='current_registration_and_product_screen_v1')
    return value


def current_scale(owner, service):
    original = current(owner, service)
    with owner.service.connect() as db:
        value, actor = _latest(db, SimpleNamespace(management=owner.service), SCALE_KIND, SCALE_ACTION)
    if not value:
        raise WorkerError('authorization_missing')
    if value.get('revoked'):
        raise WorkerError('authorization_revoked')
    if (actor != original['binding']['owner'] or
            value != scale_policy(original, value['revision'], datetime.fromisoformat(value['issued_at']))):
        raise WorkerError('authorization_scope')
    cycle(value, service.clock())
    return value


def multi_policy(original, revision, issued):
    if original['parser'] != SCALE_PARSER or original['revoked']:
        raise WorkerError('authorization_scope')
    cycle(original,issued)
    end = min(datetime.fromisoformat(original['valid_until']),issued+INTERVAL)
    value = policy(original['binding'],revision,issued,end,original['parent'])
    value.pop('offsets')
    value.pop('projection')
    value.update(parser=MULTI_PARSER,scale_revision=original['revision'],
                 endpoint=bulk.ENDPOINT, columns=list(bulk.FIELDS),page_size=scale.PAGE_SIZE,
                 query_fields=['workhead','company_name'], sort='_id asc',retries=0,redirects=False,
                 max_bytes=bulk.MAXIMUM_RESPONSE_BYTES,public_industry_terms_only=True,
                 product_daily_requests=scale.DAY_LIMIT,max_rows=scale.MAX_ROWS,
                 interval_seconds=scale.INTERVAL_SECONDS)
    return value


def current_multi(owner, service):
    original = current_scale(owner,service)
    with owner.service.connect() as db:
        value, actor = _latest(db,SimpleNamespace(management=owner.service),MULTI_KIND,MULTI_ACTION)
    if not value:
        raise WorkerError('authorization_missing')
    if value.get('revoked'):
        raise WorkerError('authorization_revoked')
    if (actor != original['binding']['owner'] or value != multi_policy(original,value['revision'],
            datetime.fromisoformat(value['issued_at']))):
        raise WorkerError('authorization_scope')
    cycle(value,service.clock())
    return value


def projection(scope):
    return {MULTI_PARSER:multi,SCALE_PARSER:scale,PARSER:leads}[scope['parser']]


def _live(owner, service, scope):
    if scope['parser']==MULTI_PARSER:
        return current_multi(owner,service)
    return current_scale(owner, service) if scope['parser'] == SCALE_PARSER else current(owner, service)


def current(owner, service):
    parent, binding = dev.latest(owner, service)
    with owner.service.connect() as con:
        value, actor = _latest(con, SimpleNamespace(management=owner.service), KIND, ACTION)
    if not value:
        raise WorkerError('authorization_missing')
    if value.get('revoked'):
        raise WorkerError('authorization_revoked')
    if service.clock() >= datetime.fromisoformat(value['valid_until']):
        raise WorkerError('authorization_expired')
    issued = datetime.fromisoformat(value['issued_at'])
    if (actor != binding['owner'] or issued < datetime.fromisoformat(parent['issued_at'])
            or value != policy(binding, value['revision'], issued, datetime.fromisoformat(parent['valid_until']),
                               parent['revision'])):
        raise WorkerError('authorization_scope')
    cycle(value, service.clock())
    return value


def cycle(value, now):
    issued = datetime.fromisoformat(value['issued_at'])
    end = datetime.fromisoformat(value['valid_until'])
    if not issued <= now < end:
        raise WorkerError('authorization_expired')
    slot = (now-issued) // INTERVAL
    return slot, min(issued + (slot+1)*INTERVAL, end)


def operation(value, slot, offset):
    return stable_id(STEP, value['revision'], str(slot), str(offset))


def check_budget(db, now, *, scale=False):
    day = now.astimezone(timezone.utc).date().isoformat()
    if scale:
        if db.execute("""SELECT count(*) FROM provider_usage WHERE provider=?
            AND substr(created_at,1,10)=?""", (SG_BCA_PROVIDER,day)).fetchone()[0] >= 200:
            raise WorkerError('request_budget')
        return
    used = db.execute("""SELECT count(*) FROM provider_usage WHERE provider=? AND operation=?
                         AND substr(created_at,1,10)=?""", (SG_BCA_PROVIDER, Page.operation, day)).fetchone()[0]
    if used >= 5:
        raise WorkerError('request_budget')


def check_scale_page(db, now, adapter):
    check_budget(db, now, scale=True)
    # Aggregate under the same lock as reserve. Each page has a unique Worker run.
    scope = adapter.value
    used = db.execute("""SELECT coalesce(sum(json_extract(checkpoint_json,'$.rows')),0)
        FROM worker_steps WHERE step_key=? AND json_extract(checkpoint_json,'$.permission')=?
        AND json_extract(checkpoint_json,'$.expires')=?""",
        (STEP,fingerprint(scope),adapter.deadline.isoformat())).fetchone()[0]
    if used + adapter.page_size > scope['max_rows']:
        raise WorkerError('request_budget')


def cleanup(service, directory, *, revoked_permission=None, parent_revoked=False):
    """Only remove ciphertext matching its own committed manifest and deletion condition."""
    with service.store.connect() as db:
        saved = db.execute("""SELECT s.run_id,s.checkpoint_json,a.revoked FROM worker_steps s
            JOIN worker_runs r ON s.run_id=r.id JOIN worker_authorizations a ON a.id=r.authorization_id
            WHERE s.step_key=?""", (STEP,)).fetchall()
    removed = 0
    for execution, raw, revoked in saved:
        meta = json.loads(raw)
        if meta['execution'] != execution or (not parent_revoked and not revoked
                and datetime.fromisoformat(meta['expires']) > service.clock() and meta['permission'] != revoked_permission):
            continue
        prefix = 'bca-' if isinstance(meta['offset'], str) else 'cr10b-'
        path = checked_path(directory / (prefix + str(UUID(execution)) + '.dpapi'))
        if not path.exists():
            continue
        if not path.is_file() or sha256(path.read_bytes()).hexdigest() != meta['sealed_sha256']:
            raise WorkerError('source_version_changed')
        path.unlink()
        removed += 1
    return removed


def _file(scope, execution):
    prefix = 'cr10b-' if scope['parser'] == PARSER else 'bca-'
    return checked_path(Path(scope['binding']['storage']) / (prefix + str(UUID(execution)) + '.dpapi'))


def _entropy(meta):
    return (STEP + ':' + fingerprint(meta)).encode()


def _persist(scope, ctx, offset, sample, deadline):
    service, execution = ctx.service, ctx.execution_id
    path = _file(scope, execution)
    with service.store.queue_write('checkpoint') as db:
        run = service._checked(db, execution, ctx.token)
        usage = db.execute("SELECT id FROM provider_usage WHERE run_id=? AND status='ok'", (execution,)).fetchone()
        if run['external_pending'] or not usage or path.exists():
            raise WorkerError('unsafe_resume')
        response = db.execute('SELECT checkpoint_json FROM worker_steps WHERE run_id=? AND step_key=?',
                              (execution, 'bca-response:'+str(usage[0]))).fetchone()
        meta = dict(execution=execution, permission=fingerprint(scope), offset=offset, usage=usage[0],
                    response_sha256=json.loads(response[0])['body_sha256'], rows=len(sample.records),
                    received=service.clock().isoformat(), expires=deadline.isoformat(),
                    more=sample.possibly_truncated, filter_shape=sample.filter_shape)
        raw = json.dumps([asdict(row) for row in sample.records], default=str, sort_keys=True).encode()
        sealed = _protect(raw, _entropy(meta))
        with path.open('xb') as stream:
            stream.write(sealed)
            stream.flush()
            os.fsync(stream.fileno())
        if _unprotect(checked_path(path).read_bytes(), _entropy(meta)) != raw:
            raise WorkerError('protected_database')
        meta['sealed_sha256'] = sha256(sealed).hexdigest()
        service._checked(db, execution, ctx.token)
        db.execute('INSERT INTO worker_steps VALUES(?,?,?,0)', (execution, STEP, json.dumps(meta)))


def read_page(service, scope, offset, *, owner=None, synthetic=False):
    if (synthetic != (owner is None) or service.authority_id != scope['binding']['worker']
            or not synthetic and _live(owner, service, scope) != scope):
        raise WorkerError('authorization_scope')
    slot, deadline = cycle(scope, service.clock())
    op = operation(scope, slot, offset)
    execution = bca.lookup_execution_id(service.authority_id, op)
    with service.store.connect() as db:
        run = db.execute("""SELECT r.*,a.revoked,a.grant_json FROM worker_runs r
            LEFT JOIN worker_authorizations a ON a.id=r.authorization_id WHERE r.id=?""", (execution,)).fetchone()
        if not run:
            return None
        if run['revoked'] != 0:
            raise WorkerError('authorization_revoked')
        grant = bca.BcaLookupAuthorization.model_validate_json(run['grant_json'])
        if (grant.authority_id != service.authority_id or grant.authorization_id != bca.PREFIX + op
                or grant.license_version != permission(scope, slot, offset) or grant.synthetic != synthetic
                or grant.scope_hash != run['scope_hash'] or grant.actor != scope['binding']['owner']):
            raise WorkerError('authorization_scope')
        if run['status'] not in ('partial','completed') or run['external_pending']:
            raise WorkerError('unsafe_resume')
        receipt = json.loads(run['receipt_json'])
        item = db.execute('SELECT checkpoint_json FROM worker_steps WHERE run_id=? AND step_key=?',
                          (execution, STEP)).fetchone()
        if not item:
            raise WorkerError('unsafe_resume')
        meta = json.loads(item[0])
        call = db.execute("""SELECT s.checkpoint_json FROM provider_usage u JOIN worker_steps s
            ON s.run_id=u.run_id AND s.step_key='bca-response:'||u.id
            WHERE u.run_id=? AND u.id=? AND u.status='ok' AND u.operation=? AND u.provider=?""",
            (execution, meta['usage'], Page.operation if scope['parser']==PARSER else SCALE_OPERATION,
             SG_BCA_PROVIDER)).fetchone()
    if (not call or json.loads(call[0])['body_sha256'] != meta['response_sha256']
            or receipt['synthetic'] is not synthetic or receipt['execution_id'] != execution
            or receipt['actual_requests'] != 1 or receipt['processed_records'] != meta['rows']
            or meta['execution'] != execution or meta['offset'] != offset or meta['permission'] != fingerprint(scope)
            or meta['expires'] != deadline.isoformat() or run['source_version'] != permission(scope, slot, offset)):
        raise WorkerError('authorization_scope')
    path = _file(scope, execution)
    if not path.is_file() or path.stat().st_size > 524288:
        raise WorkerError('protected_database')
    sealed = path.read_bytes()
    if sha256(sealed).hexdigest() != meta.pop('sealed_sha256'):
        raise WorkerError('source_version_changed')
    items = json.loads(_unprotect(sealed, _entropy(meta)))
    if len(items) != meta['rows'] or service.clock() >= deadline:
        raise WorkerError('source_rights')
    rows = tuple(bulk.Observation(r['name'], r['uen'], r['address'],
                 date.fromisoformat(r['expiry']) if r['expiry'] else None, tuple(r['phones']),
                 r.get('workhead', bulk.WORKHEAD)) for r in items)
    if not synthetic and _live(owner, service, scope) != scope:
        raise WorkerError('authorization_scope')
    return bulk.Sample(rows, meta['more'], meta['filter_shape'])


def permission(value, slot, offset):
    query = projection(value).plan(offset)
    return fingerprint(dict(scope=value, slot=slot, query=query))


class Page(BulkLookup):
    operation = 'bca_cr10b_leads'
    operations = frozenset({operation})
    parser_version = PARSER

    def __init__(self, service, scope, offset, *, owner=None, fixture_transport=None):
        synthetic = fixture_transport is not None
        if (service.collection_only or (owner is None) != synthetic or fixture_transport is bca._get
                or scope['binding']['worker'] != service.authority_id
                or synthetic and Path(scope['binding']['storage']) != service.path.parent):
            raise WorkerError('authorization_scope')
        self.owner, self.value, self.offset = owner, scope, offset
        self.scaled = scope['parser'] in (SCALE_PARSER,MULTI_PARSER)
        if self.scaled:
            self.operation = SCALE_OPERATION
            self.operations = frozenset({SCALE_OPERATION})
            self.industry = 'bca_materials_supply'
            self.interval = scale.INTERVAL_SECONDS
            self.parser_version = scope['parser']
            if scope['parser']==MULTI_PARSER and multi.parts(offset)[0]=='keyword':
                self.parser_version = 'sg_bca_keyword_projection.v2'
            self.page_size = projection(scope).plan(offset)['maximum_records']
        self.worker_path = service.path
        self.transport = fixture_transport if synthetic else bca._get
        now = service.clock()
        self.slot, self.deadline = cycle(scope, now)
        self.decision = Ticket(UUID(operation(scope, self.slot, offset)), UUID(scope['binding']['owner']),
                               now, min(self.deadline, now+timedelta(minutes=3)), synthetic)
        self._configure(service, self.decision, permission(scope, self.slot, offset),
                        ['registry_identity','contact_evidence'], dev.POLICY + ' BCA page')
        self.verify(service)

    def verify(self, service):
        now = service.clock()
        if not self.decision.issued_at <= now < self.decision.valid_until:
            raise WorkerError('authorization_expired')
        if (not self.decision.synthetic and (self.transport is not bca._get or _live(self.owner, service, self.value) != self.value)
                or self.permission_version != permission(self.value, self.slot, self.offset)):
            raise WorkerError('authorization_scope')

    def stage(self, service):
        with service.store.connect() as db:
            if self.scaled:
                check_scale_page(db, service.clock(), self)
            else:
                check_budget(db, service.clock())
        previous = None
        if self.value['parser']==SCALE_PARSER:
            code, first, size = scale.parts(self.offset)
            if first:
                previous = f'{code}:{first-scale.PAGE_SIZE}:{scale.PAGE_SIZE}'
        elif not self.scaled and self.offset:
            previous = self.offset - bulk.MAXIMUM_RECORDS
        if previous is not None:
            prev = read_page(service, self.value, previous,
                             owner=self.owner, synthetic=self.decision.synthetic)
            if not prev or not prev.possibly_truncated:
                raise WorkerError('unsafe_resume')
        if not self.decision.synthetic:
            dev.cache_directory(self.owner.directory, create=True)
        super().stage(service)

    def query(self):
        return projection(self.value).plan(self.offset)

    def decode(self, body):
        self.sample = projection(self.value).parse(body, self.offset)
        return self.sample

    def execute(self, context):
        result = super().execute(context)
        _persist(self.value, context, self.offset, self.sample, self.deadline)
        return result
