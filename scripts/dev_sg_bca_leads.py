"""DEV_LOCAL BCA product commands. Output is restricted to execution and quality aggregates."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from uuid import uuid4

import d4_workspaces as workspaces
from dev_acra_c_review import actual_stores, workspace_binding
from dev_acra_c_rights import require_local_target
from dev_local_owner import DevLocalOwner
from windows_dev import ROOT
from verdantrock_leads.api.auth import ApiError, Principal
from verdantrock_leads.api.fusion_routes import map_observations
from verdantrock_leads.b2b_sources.acra.isolated_candidates import CandidateStore
from verdantrock_leads.cleaning import normalize_match_text
from verdantrock_leads.lead_collection import sg_bca_leads as leads
from verdantrock_leads.lead_collection.contracts import fingerprint, stable_id
from verdantrock_leads.lead_collection.formal_leads import LEAD, FormalLeadService
from verdantrock_leads.lead_collection.fusion import permitted_place
from verdantrock_leads.lead_collection.service import LeadCollectionService
from verdantrock_leads.worker import sg_bca_leads as flow
from verdantrock_leads.worker.collection_live import CollectionRightsAccess
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.worker.runtime import Worker
from verdantrock_leads.worker.service import WorkerService

TITLE = 'SG-BCA-BULK-LEAD-02'
NOTICE = ('BCA Listing of Registered Contractors | ' + leads.SOURCE + ' | ' + flow.bca.LICENCE)


def maintain(directory):
    """Use the existing local maintenance loop. Never initiate a provider request."""
    cache = workspaces.safe_path(directory / flow.dev.CACHE)
    if not cache.is_dir() or not (any(cache.glob('cr10b-*.dpapi')) or any(cache.glob('bca-*.dpapi'))):
        return 0
    with workspaces.file_lock(directory/'dev-standing-review.lock'):
        owner = DevLocalOwner(directory, read_only=True)
        worker = WorkerService(directory/'worker.sqlite3')
        binding = flow.dev.binding_for(owner, worker)
        with owner.service.connect() as db:
            parent, actor = flow._latest(db, flow.SimpleNamespace(management=owner.service),
                                         flow.dev.KIND, flow.dev.ACTION)
        revoked = bool(parent and actor == binding['owner'] and parent.get('binding') == binding
                       and parent.get('revoked') is True)
        return flow.cleanup(worker, flow.dev.cache_directory(directory), parent_revoked=revoked)


def review_product(owner, worker, connection, *, revoke, execute):
    from dev_sg_contact_access import review, sign
    parent, binding = flow.dev.latest(owner, worker)
    active = None
    try:
        active = flow.current(owner, worker)
    except WorkerError as error:
        if error.code not in ('authorization_missing', 'authorization_revoked', 'authorization_expired'):
            raise
    if active and not revoke:
        return dict(state='active', valid_until=active['valid_until'], external_requests=0)
    if not active and revoke:
        return dict(state='inactive', external_requests=0)
    if not execute:
        return dict(state='review_required', external_requests=0)
    until = datetime.fromisoformat(parent['valid_until'])
    message = ('撤销 BCA 产品常设范围，停止读取并清理本修订的加密候选。保留审计。' if revoke else
        '批准 DEV_LOCAL_STANDING_V1 的 BCA CR10B 产品常设范围？仅当前 Owner、工作区、Worker，至 '
        + until.astimezone(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M') + '（北京时间）。\n'
        '仅手动委派，Worker 不依赖登录。每 30 天一批，最多 50 条，每日 UTC 最多 5 次，每页 10 条、256 KiB，'
        '无重试、零费用。仅新加坡公司名称、UEN、工作类别、到期日、门牌、街道、单元、楼名、公开业务电话。\n'
        '确认来源许可、企业联系方式处理依据和本机留存权。排除私人信息，不留响应原文。仅中国本机 DPAPI '
        '加密隔离候选，最多 30 天且不超过授权期。允许复读分析、内部获权关联和准入预览。'
        '双方获权时与 ACRA 候选、地图企业及正式线索身份键去重（待复核记录仅比对内部 ID）。'
        '禁止正式写入、CRM、外传、导出和触达。\n' + NOTICE)
    owner, employee, worker = review(owner.directory, connection, message, title=TITLE)
    if flow.dev.latest(owner, worker) != (parent, binding) or employee['id'] != binding['owner']:
        raise WorkerError('authorization_scope')
    key = uuid4()
    value = (dict(revision=str(key), previous=active['revision'], revoked=True) if revoke else
             flow.policy(binding, key, worker.clock(), until, parent['revision']))
    sign(owner, employee, connection, flow.KIND, flow.ACTION, key, value)
    if revoke:
        removed = flow.cleanup(worker, flow.dev.cache_directory(owner.directory), revoked_permission=fingerprint(active))
        return dict(state='revoked', removed=removed, external_requests=0)
    if flow.current(owner, worker) != value:
        raise WorkerError('revision_conflict')
    return dict(state='active', valid_until=value['valid_until'], external_requests=0)


def candidate_index(directory, connection, *, coverage=None):
    stores = actual_stores(directory, connection, background=True)
    if not stores or not stores['rights_registry']:
        raise WorkerError('source_rights')
    access = CollectionRightsAccess(stores['rights_registry'])
    access.require()
    store = CandidateStore(stores['candidate'], require_revision=access.require, admitted_revisions=access.current,
                           observed_seal=stores['observed_seal'])
    count, _ = store.workbench_counts()
    rows, partial = store.fusion_observations(limit=100000)
    keys, names = set(), set()
    for row in rows:
        fields = row['fields']
        if not leads.bulk.valid_uen(fields['uen']):
            return None, set()
        keys.add(leads.enterprise_id(fields['uen']))
        if coverage is not None:
            covered = coverage.setdefault(leads.enterprise_id(fields['uen']), set())
            if fields.get('entity_name'):
                covered.add('name')
            if fields.get('primary_ssic_code') or fields.get('secondary_ssic_code'):
                covered.add('company_type')
            if fields.get('registered_address'):
                covered.add('address')
            if fields.get('business_phone') or fields.get('business_email'):
                covered.add('business_contact')
        names.add(normalize_match_text(fields['entity_name']))
    if partial or len(keys) != count:
        return None, set()
    return keys, names


def place_names(owner, connection):
    from dev_sg_overture_review import current_permission
    service = LeadCollectionService(owner.directory/'leads.sqlite3', owner.directory/'osm_leads.sqlite3',
                                    config_dir=ROOT/'config', allow_writes=False)
    service.overture.permission_source = lambda: current_permission(owner, connection)
    places, partial = map_observations(service)
    names = set()
    for row in places:
        if row.synthetic:
            continue
        safe = permitted_place(row)
        if safe and 'map_api:association' in row.permitted_destinations:
            names.add(normalize_match_text(safe.fields['company_name']))
        else:
            partial = True
    return names, partial


def summarize(owner, worker, connection, scope, records, manifests):
    if flow.current(owner, worker) != scope:
        raise WorkerError('authorization_scope')
    with owner.service.connect() as db:
        formal = {r[0] for r in db.execute("""SELECT json_extract(value,'$.enterprise_id') FROM objects
            WHERE kind=? AND owner=? AND json_extract(value,'$.synthetic')=0""", (LEAD, scope['binding']['owner']))}
    pool, names = candidate_index(owner.directory, connection)
    places, partial = place_names(owner, connection)
    day = worker.clock().astimezone(timezone(timedelta(hours=8))).date()
    counts = leads.stats(records, day, formal, pool, existing_names=names | places, partial=partial)
    counts.update(formal_keys=len(formal), candidate_keys=len(pool) if pool is not None else None,
                  map_names=len(places), map_partial=partial, retained_companies=counts['companies'],
                  retained_rows=len(records), formal_writes=0)
    # Passing a company profile through the normal gate does not grant a destination.
    evidence = {}
    for row, meta in zip(records, manifests, strict=True):
        item = leads.admission(row, scope['revision'], datetime.fromisoformat(meta['received']),
                               datetime.fromisoformat(meta['expires']))
        if item and (item.enterprise_id not in evidence or
                     len(item.qualification_fields) > len(evidence[item.enterprise_id].qualification_fields)):
            evidence[item.enterprise_id] = item
    principal = Principal(employee_id=scope['binding']['owner'], role='admin', countries=['SG'])
    service = FormalLeadService(owner.service, evidence.get, verify_owner=owner._current,
                                require_complete_profile=True)
    decisions = Counter()
    for key in evidence.keys() - formal:
        preview = service.preview(principal, key)
        decisions[preview['blocked_reason'] or 'eligible'] += 1
    counts.update(formal_preview=dict(decisions), without_registration_id=counts['companies']-len(evidence))
    if flow.current(owner, worker) != scope:
        raise WorkerError('authorization_scope')
    return counts


WRITE_KIND = 'sg_bca_formal_scope'
WRITE_ACTION = 'sg_bca_formal_scope_review'


def previous_batch(service, actor, key):
    try:
        return service.batch_operation(actor, key)
    except ApiError as exc:
        if exc.code != 'not_found':
            raise
        return None


def grant_profile_fields(service, actor, key, items, expiry):
    from verdantrock_leads.lead_collection.formal_leads import DestinationReview, ProfileDestinationReview
    review = DestinationReview(dataset_id=leads.DATASET_ID, review_reference=key,
                               expires_at=expiry, lead_fields=['name','registration_id'])
    service.review_destination(actor, stable_id('bca_destination', key), review)
    for identity, evidence in sorted(items.items()):
        for field in evidence.qualification_fields:
            decision = ProfileDestinationReview(enterprise_id=identity, evidence_id=field.evidence_id,
                evidence_revision=field.revision, review_reference=key, expires_at=expiry, crm=False)
            service.review_profile_destination(actor, stable_id('bca_field', key, field.evidence_id), decision)


def publish_admitted(owner,connection,service,actor,items):
    """Snapshot only the committed, currently readable corporate fields. Never reissue admission."""
    from dev_company_records import DB_NAME,installed,sg_business
    if not (owner.directory/DB_NAME).is_file():return
    archive=installed(owner.directory,owner.require_existing(connection))
    if not archive:return
    with owner.service.connect() as db:
        for identity,source in items.items():
            row=service._find(db,service._lead_id(identity))
            if not row or not row['value'].get('complete_profile_admission'):continue
            current=service._current_evidence(identity,lambda:source)
            view=service._profile_view(db,actor,row,current)
            sg_business(archive,service,db,actor,row,current,view)


def grant_and_admit(service, actor, key, items, expiry):
    prior = previous_batch(service, actor, key)
    if prior:
        return prior
    grant_profile_fields(service,actor,key,items,expiry)
    preview = service.batch_preview(actor)
    if preview['eligible'] != len(items):
        raise WorkerError('revision_conflict')
    return service.admit_batch(actor, key, preview['revision'], confirmed=True)


def admit_chunks(bind, actor, operation, pending, approved, expiry):
    """Use the frozen signing order even if the previous invocation committed a prefix."""
    from verdantrock_leads.lead_collection.formal_leads import BATCH_ADMISSION_LIMIT
    ordered = sorted(approved)
    if any(approved.get(k)!=v.source_revision for k,v in pending.items()):
        raise WorkerError('revision_conflict')
    admitted = 0
    for start in range(0,len(ordered),BATCH_ADMISSION_LIMIT):
        keys = ordered[start:start+BATCH_ADMISSION_LIMIT]
        part = operation if len(ordered)<=BATCH_ADMISSION_LIMIT else stable_id('bca_chunk',operation,str(start))
        chunk = {k:pending[k] for k in keys if k in pending}
        service = bind(chunk)
        prior = previous_batch(service,actor,part)
        if prior:
            if chunk or prior['admitted'] != len(keys):
                raise WorkerError('revision_conflict')
            continue
        if len(chunk) != len(keys):
            raise WorkerError('revision_conflict')
        receipt = grant_and_admit(service,actor,part,chunk,expiry)
        admitted += receipt['admitted']
    return admitted


def delta_key(revision, slot, revisions):
    return stable_id(WRITE_KIND, revision, str(slot), 'increment', fingerprint(revisions))


def approved_increments(owner, scope, slot):
    """Read each separately signed cohort, never repurpose a previous decision."""
    from verdantrock_leads.worker.collection_live import _verified_decision
    approved = {}
    with owner.service.connect() as db:
        keys = [r[0] for r in db.execute(
            "SELECT natural_key FROM objects WHERE kind=? AND json_extract(value,'$.increment')=1 "
            "AND json_extract(value,'$.parent')=? AND json_extract(value,'$.slot')=? ORDER BY rowid",
            (WRITE_KIND, fingerprint(scope), slot))]
        for key in keys:
            value, actor = _verified_decision(db,owner.service,WRITE_KIND,key,WRITE_ACTION)
            if (actor != scope['binding']['owner'] or value['parent'] != fingerprint(scope)
                    or value['slot'] != slot or value.get('crm') is not False
                    or key != delta_key(scope['revision'],slot,value['profiles'])
                    or value['operation'] != stable_id('bca_admit',key)):
                raise WorkerError('authorization_scope')
            approved.update(value['profiles'])
    return approved


def formal_scope(owner, scope, slot, *, supplement=False, increment=None):
    from verdantrock_leads.worker.collection_live import _verified_decision
    key = stable_id(WRITE_KIND, scope['revision'], str(slot), 'oneclick') if supplement else stable_id(WRITE_KIND, scope['revision'], str(slot))
    if increment:
        key = delta_key(scope['revision'],slot,increment)
    with owner.service.connect() as db:
        if not db.execute('SELECT 1 FROM objects WHERE kind=? AND natural_key=?', (WRITE_KIND,key)).fetchone():
            return None
        value, actor = _verified_decision(db, owner.service, WRITE_KIND, key, WRITE_ACTION)
    if actor != scope['binding']['owner'] or value['parent'] != fingerprint(scope) or value['slot'] != slot:
        raise WorkerError('authorization_scope')
    return value


def profiles(records, manifests, scope):
    evidence = {}
    for row, meta in zip(records, manifests, strict=True):
        item = leads.admission(row, scope['revision'], datetime.fromisoformat(meta['received']),
                               datetime.fromisoformat(meta['expires']))
        if item and (item.enterprise_id not in evidence or
                     len(item.qualification_fields) > len(evidence[item.enterprise_id].qualification_fields)):
            evidence[item.enterprise_id] = item
    return evidence


def additional_registrations(owner, worker, extension, legacy, *, pages=None):
    from dev_sg_bca_scale import retained
    from verdantrock_leads.lead_collection.sg_multisource import add_registration
    if not legacy:
        return {}
    records, manifests, *_ = pages() if pages else retained(owner,worker,extension)
    output = {}
    for row, meta in zip(records,manifests,strict=True):
        if row.workhead!='CR10A' or not row.uen:
            continue
        fresh = leads.admission(row,extension['revision'],datetime.fromisoformat(meta['received']),
                                datetime.fromisoformat(meta['expires']))
        updated = add_registration(legacy.get(fresh.enterprise_id),fresh)
        if updated:
            output[updated.enterprise_id]=updated
    return output


def review_extra_field(service, actor, updated, field):
    from verdantrock_leads.lead_collection.formal_leads import ProfileDestinationReview
    key=stable_id('sg_bca_add_registration',updated.enterprise_id,field.revision)
    decision=ProfileDestinationReview(enterprise_id=updated.enterprise_id,evidence_id=field.evidence_id,
        evidence_revision=field.revision,review_reference=key,expires_at=field.expires_at,crm=False)
    return service.review_profile_destination(actor,key,decision)


class DailyBcaProfiles:
    """Bounded hot window for a single authorized DEV_LOCAL desktop.

    Only the normal read projection may use it. Commands, admissions, export,
    CRM and the source worker always use the independent live path.
    """
    def __init__(self, owner, version, session):
        from threading import Lock
        self.owner = owner
        self.version = version
        self.session = session
        self.lock = Lock()
        self._clear()

    def _clear(self):
        self.key = None
        self.until = 0
        self.pages = {}
        self.profiles = {}

    def expire(self):
        from time import monotonic
        with self.lock:
            if self.key is not None and (monotonic() >= self.until or self.version()!=self.key[0] or not self.session()):
                self._clear()

    def _key(self, worker):
        from dev_sg_bca_scale import SG
        scope = flow.current(owner=self.owner,service=worker)
        extension = flow.current_scale(self.owner,worker)
        now = worker.clock()
        return (self.version(), now.astimezone(SG).date(),
                tuple((fingerprint(s),flow.cycle(s,now)) for s in (scope,extension)))

    def _intact(self, worker):
        from hashlib import sha256
        from verdantrock_leads.lead_collection.acra_capture_host import checked_path
        flow.dev.cache_directory(self.owner.directory)
        for path, (expected,expires) in self.pages.items():
            checked_path(path)
            if (worker.clock() >= expires or not path.is_file() or path.stat().st_size > 524288
                    or sha256(path.read_bytes()).hexdigest()!=expected):
                return False
        return bool(self.pages)

    def read(self, owner, identities):
        from time import monotonic
        if owner is not self.owner or not identities:
            return {}
        with self.lock:
            if not self.session():
                self._clear()
                raise WorkerError('authorization_revoked')
            worker = WorkerService(owner.directory/'worker.sqlite3')
            try:
                key = self._key(worker)
            except WorkerError:
                self._clear()
                # A single earlier scope can still be valid without the extension.
                return read_formal(owner,identities)
            try:
                if (key==self.key and monotonic()<self.until and set(identities)<=self.profiles.keys()
                        and self._intact(worker) and self.version()==key[0]):
                    return {k:self.profiles[k] for k in identities}
                self._clear()
                def remember(scope, meta):
                    path = flow._file(scope,meta['execution'])
                    self.pages[path] = (meta['sealed_sha256'], datetime.fromisoformat(meta['expires']))
                profiles = read_formal(owner,identities,on_page=remember)
                if profiles and len(profiles)<=100 and self.pages and self.version()==key[0]:
                    self.profiles = profiles
                    self.key = key
                    self.until = monotonic()+90
                else:
                    self._clear()
                return profiles
            except Exception:
                self._clear()
                raise


def read_formal(owner, identities, *, on_page=None):
    """Resolve only the independently approved BCA cohort, never expose general cache contents."""
    if not identities or not (owner.directory/flow.dev.CACHE).is_dir():
        return {}
    with owner.service.connect() as db:
        if not db.execute('SELECT 1 FROM objects WHERE kind=?', (WRITE_KIND,)).fetchone():
            return {}
    worker = WorkerService(owner.directory/'worker.sqlite3')
    scope = flow.current(owner, worker)
    legacy = _approved_profiles(owner, worker, scope, identities, on_page=on_page)
    try:
        extension = flow.current_scale(owner,worker)
    except WorkerError as error:
        if error.code in ('authorization_missing','authorization_expired','authorization_revoked'):
            return legacy
        raise
    # Reuse this request's verified pages for supplementary registrations.
    # No fetching: retained receives no update function.
    scale_pages = None
    def pages():
        nonlocal scale_pages
        if scale_pages is None:
            from dev_sg_bca_scale import retained
            scale_pages = retained(owner,worker,extension)
            if on_page:
                for meta in scale_pages[1]:
                    on_page(extension,meta)
        return scale_pages

    merged={**_approved_profiles(owner,worker,extension,set(identities)-legacy.keys(),pages=pages), **legacy}
    from verdantrock_leads.lead_collection.formal_leads import GRANT
    with owner.service.connect() as db:
        reviewed=db.execute("""SELECT 1 FROM objects WHERE kind=? AND owner=?
            AND json_extract(value,'$.review.review_reference')=natural_key
            AND json_extract(value,'$.scope')='singapore_company_profile' LIMIT 1""",
            (GRANT,extension['binding']['owner'])).fetchone()
    if reviewed and legacy:
        supplements=additional_registrations(owner,worker,extension,legacy,pages=pages)
        reader=FormalLeadService(owner.service,supplements.get,verify_owner=owner._current)
        with owner.service.connect() as db:
            for key,updated in supplements.items():
                extra=updated.qualification_fields[-1]
                if any(field.revision==extra.revision for field,_,_ in
                       reader._profile_grants(db,updated,now=worker.clock())):
                    merged[key]=updated
    if scale_pages is not None and flow.current_scale(owner,worker)!=extension:
        raise WorkerError('authorization_scope')
    return merged


def _approved_profiles(owner, worker, scope, identities, *, pages=None, on_page=None):
    slot, expiry = flow.cycle(scope, worker.clock())
    approved = {}
    for supplement in (False, True):
        decision = formal_scope(owner, scope, slot, supplement=supplement)
        if decision:
            approved.update(decision['profiles'])
    approved.update(approved_increments(owner,scope,slot))
    if not set(identities).intersection(approved):
        return {}
    flow.dev.cache_directory(owner.directory)
    if scope['parser']==flow.SCALE_PARSER:
        from dev_sg_bca_scale import retained, SG
        records, manifests, *_ = pages() if pages else retained(owner,worker,scope)
        # Only an exact approved observation may satisfy the named field reviews.
        today = worker.clock().astimezone(SG).date()
        pairs = [(row,meta) for row,meta in zip(records,manifests,strict=True)
                 if leads.observation_id(row) in identities and flow.scale.eligible(row,today) and
                 approved.get(leads.observation_id(row)) == leads.admission(
                     row,scope['revision'],datetime.fromisoformat(meta['received']),expiry).source_revision]
        records = [row for row,_ in pairs]
        manifests = [meta for _,meta in pairs]
    else:
        records, manifests = [], []
        for offset in leads.OFFSETS:
            page = flow.read_page(worker, scope, offset, owner=owner)
            if page is None:
                break
            records.extend(page.records)
            meta = page_manifest(worker, scope, slot, offset)[1]
            if on_page:
                on_page(scope,meta)
            manifests.extend([meta]*len(page.records))
            if not page.possibly_truncated:
                break
    items = profiles(records, manifests, scope)
    if worker.clock() >= expiry or flow._live(owner, worker, scope) != scope:
        return {}
    return {k:v for k,v in items.items() if k in identities and approved.get(k)==v.source_revision}


def page_manifest(worker, scope, slot, offset):
    execution = flow.bca.lookup_execution_id(worker.authority_id, flow.operation(scope, slot, offset))
    with worker.store.connect() as db:
        meta = json.loads(db.execute('SELECT checkpoint_json FROM worker_steps WHERE run_id=? AND step_key=?',
                                    (execution, flow.STEP)).fetchone()[0])
    return execution, meta


def renew_signed_profiles(owner, worker, connection, scope, records, manifests, formal, update):
    """A new cycle needs both fresh evidence and a new Owner destination decision."""
    from dev_sg_contact_access import review, sign
    slot, expiry = flow.cycle(scope,worker.clock())
    if not slot or not formal:
        return 0
    previously = set()
    for prior in range(slot):
        for supplement in (False,True):
            previous = formal_scope(owner,scope,prior,supplement=supplement)
            if previous:
                previously.update(previous['profiles'])
        previously.update(approved_increments(owner,scope,prior))
    if not previously.intersection(formal):
        return 0
    # Never renew from an older slot or with incomplete, expired or ineligible fields.
    pairs = [(r,meta) for r,meta in zip(records,manifests,strict=True)
             if leads.observation_id(r) in previously.intersection(formal)
             and datetime.fromisoformat(meta['expires'])==expiry
             and flow.cycle(scope,datetime.fromisoformat(meta['received']))[0]==slot
             and r.address and r.phones]
    items=profiles([r for r,_ in pairs],[meta for _,meta in pairs],scope)
    if not items:
        return 0
    revisions={k:v.source_revision for k,v in items.items()}
    key=delta_key(scope['revision'],slot,revisions)
    operation=stable_id('bca_admit',key)
    intent=dict(parent=fingerprint(scope),slot=slot,expires=expiry.isoformat(),crm=False,
                profiles=revisions,operation=operation,increment=True,renewal=True)
    decision=formal_scope(owner,scope,slot,increment=revisions)
    if decision is None:
        update('review',len(items))
        owner,employee,worker=review(owner.directory,connection,
            f'本期取得 {len(items)} 家原有企业的新加坡 BCA 登记。是否按新证据更新正式线索的企业名称、登记号、登记地址、业务类型和业务电话？'
            f'保留企业身份及跟进记录，授权至 {expiry.isoformat()}。历史登记不代表当前资质。不含营销、导出或 CRM。\n'+NOTICE,
            title=TITLE)
        if employee['id']!=scope['binding']['owner'] or flow._live(owner,worker,scope)!=scope:
            raise WorkerError('authorization_scope')
        sign(owner,employee,connection,WRITE_KIND,WRITE_ACTION,key,intent)
    else:
        owner=DevLocalOwner(owner.directory)
    if (formal_scope(owner,scope,slot,increment=revisions)!=intent or worker.clock()>=expiry
            or flow._live(owner,worker,scope)!=scope):
        raise WorkerError('authorization_scope')
    current=owner.require_existing(connection)
    if current['id']!=scope['binding']['owner']:
        raise WorkerError('authorization_scope')
    actor=Principal(employee_id=current['id'],role='admin',countries=current['value']['countries'])
    def verify(db):
        user=owner._current(db)
        return user if user and owner._reusable(db,user,connection,datetime.now(timezone.utc)) else None
    service=FormalLeadService(owner.service,items.get,verify_owner=verify,require_complete_profile=True)
    grant_profile_fields(service,actor,operation,items,expiry)
    publish_admitted(owner,connection,service,actor,items)
    return len(items) if not decision else 0


def admit(owner, worker, connection, scope, records, manifests, execute, *, selection=None, on_approved=None):
    from dev_sg_contact_access import review, sign
    slot, expiry = flow.cycle(scope, worker.clock())
    supplement = selection is not None
    signed = formal_scope(owner, scope, slot, supplement=supplement)
    parts = [scope['revision'], str(slot)] + (['oneclick'] if supplement else [])
    operation = stable_id('bca_admit', *parts)
    actor = Principal(employee_id=scope['binding']['owner'], role='admin', countries=['SG'])
    def bind(host, items):
        def verify(db):
            current = host._current(db)
            if current and host._reusable(db, current, connection, datetime.now(timezone.utc)):
                return current
        def cohort():
            if flow._live(host, worker, scope) != scope or worker.clock() >= expiry:
                raise WorkerError('authorization_scope')
            return items
        return FormalLeadService(host.service, items.get, verify_owner=verify,
                                 admission_cohort=cohort, require_complete_profile=True)
    if signed and not supplement:
        receipt = previous_batch(bind(owner, {}), actor, operation)
        if receipt:
            return dict(state='committed', operation=operation, admitted=receipt['admitted'], replay=True)
    pool, names = candidate_index(owner.directory, connection)
    places, partial = place_names(owner, connection)
    if partial or pool is None:
        raise WorkerError('source_rights')
    with owner.service.connect() as db:
        formal = {r[0] for r in db.execute("""SELECT json_extract(value,'$.enterprise_id') FROM objects
            WHERE kind=? AND json_extract(value,'$.synthetic')=0""", (LEAD,))}
    items = {k:v for k,v in profiles(records, manifests, scope).items() if k not in formal
             and (k not in pool and normalize_match_text(v.name) not in names | places
                  or supplement and k in selection.enrich and k in pool)
             and (not supplement or k in selection.eligible)
             and {f.field for f in v.qualification_fields if f.ready_for_review(worker.clock())}
             == {'company_type','business_contact','address'}}
    if not items or not execute:
        return dict(state='review_required' if items else 'empty', eligible=len(items))
    if supplement and set(items) != selection.eligible:
        raise WorkerError('revision_conflict')
    key = stable_id(WRITE_KIND, *parts)
    intent = dict(parent=fingerprint(scope), slot=slot, expires=expiry.isoformat(), crm=False,
                  profiles={k:v.source_revision for k,v in items.items()}, operation=operation)
    if supplement:
        key=delta_key(scope['revision'],slot,intent['profiles'])
        operation=stable_id('bca_admit',key)
        intent.update(increment=True,operation=operation)
        signed=formal_scope(owner,scope,slot,increment=intent['profiles'])
    if not signed:
        dated = sum(1 for r in records if leads.observation_id(r) in items and
                    r.expiry and r.expiry >= worker.clock().astimezone(timezone(timedelta(hours=8))).date())
        categories = Counter(r.workhead for r in records if leads.observation_id(r) in items)
        summary = '、'.join(f'{code} {count} 家' for code,count in sorted(categories.items()))
        message = (f'补充原 BCA 权限并立即写入 {len(items)} 家去重后的新加坡正式线索？\n{summary}。'
                   f'其中 {dated} 条目录登记在期。按官方登记认定基本业务类型，不代表实际生产或现行资质。\n'
                   '本次单独批准使用 BCA 公司名称、UEN、登记地址、行业类别和公开业务电话用于内部正式线索。'
                   '仅限本批证据，保留现有正式线索身份、审计及操作回执，字段沿用加密候选期限，'
                   f'至 {expiry.astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")}（北京时间）。'
                   '到期或撤权后不再显示相应字段。禁止 CRM、外传、导出和触达。\n' + NOTICE)
        if supplement:
            message = (f'新增企业 {len(selection.new)} 家，沿用原企业身份补全候选 {len(selection.enrich)} 家。'
                       '保留原候选和来源证据。\n' + message)
        owner, employee, worker = review(owner.directory, connection, message, title=TITLE)
        if employee['id'] != actor.employee_id or flow._live(owner, worker, scope) != scope:
            raise WorkerError('authorization_scope')
        sign(owner, employee, connection, WRITE_KIND, WRITE_ACTION, key, intent)
    else:
        owner = DevLocalOwner(owner.directory)
        if signed != dict(intent, profiles=signed['profiles']):
            raise WorkerError('revision_conflict')
        intent = signed
    if formal_scope(owner,scope,slot,supplement=supplement,increment=intent['profiles'] if supplement else None) != intent:
        raise WorkerError('revision_conflict')
    if on_approved:
        on_approved()
    admitted = admit_chunks(lambda chunk:bind(owner,chunk),actor,operation,items,intent['profiles'],expiry)
    publish_admitted(owner,connection,bind(owner,items),actor,items)
    return dict(state='committed', operation=operation, admitted=admitted, replay=False)


def command(directory, connection, action, execute, *, progress=None):
    from dev_sg_contact_access import normal
    owner, worker = DevLocalOwner(directory, read_only=True), WorkerService(directory/'worker.sqlite3')
    if action in ('bca-leads-review', 'bca-leads-revoke'):
        return review_product(owner, worker, connection, revoke=action.endswith('revoke'), execute=execute)
    scope = flow.current(owner, worker)
    fetch = action in ('bca-leads-fetch','bca-oneclick') and execute
    cache = flow.dev.cache_directory(directory, create=fetch)
    removed = flow.cleanup(worker, cache)
    slot, deadline = flow.cycle(scope, worker.clock())
    if fetch:
        normal(connection)
        require_local_target(workspace_binding(directory, connection, background=True))
        # Verify encryption before making the first reservation.
        if flow._unprotect(flow._protect(b'BCA', b'projection'), b'projection') != b'BCA':
            raise WorkerError('protected_database')
    records, manifests, calls = [], [], []
    new_calls = new_rows = 0
    more = True
    for offset in leads.OFFSETS:
        if not more:
            break
        if flow.cycle(scope, worker.clock())[0] != slot:
            raise WorkerError('authorization_expired')
        page = flow.read_page(worker, scope, offset, owner=owner)
        if page is None:
            if not fetch:
                break
            adapter = flow.Page(worker, scope, offset, owner=owner)
            adapter.stage(worker)
            Worker(worker, lease_seconds=90).run_once(execution_id=adapter.execution)
            page = flow.read_page(worker, scope, offset, owner=owner)
            if page is None:
                raise WorkerError('unsafe_resume')
            new_calls += 1
            new_rows += len(page.records)
        execution, meta = page_manifest(worker, scope, slot, offset)
        calls.append(dict(offset=offset, execution=execution, usage=meta['usage'], rows=meta['rows'],
                          received=meta['received'], response_sha256=meta['response_sha256']))
        records.extend(page.records)
        if progress:
            progress('collecting',len(records))
        manifests.extend([meta]*len(page.records))
        more = page.possibly_truncated
    result = dict(state='retained' if calls else 'cache_missing', pages=calls, more=more,
                  retained_until=deadline.isoformat(), new_requests=new_calls, new_retained_rows=new_rows,
                  cleaned=removed, attribution=NOTICE)
    if action == 'bca-oneclick' and execute:
        from dev_sg_bca_oneclick import process
        progress('matching', len(records))
        candidates = {}
        pool, names = candidate_index(directory, connection, coverage=candidates)
        places, partial = place_names(owner, connection)
        if pool is None or partial:
            raise WorkerError('source_rights')
        with owner.service.connect() as db:
            formal = {r[0] for r in db.execute("""SELECT json_extract(value,'$.enterprise_id') FROM objects
                WHERE kind=? AND json_extract(value,'$.synthetic')=0""", (LEAD,))}
        return process(records, formal, candidates, names | places, progress,
                       lambda selected: admit(owner,worker,connection,scope,records,manifests,True,selection=selected),
                       new_calls)
    if action == 'bca-leads-admit':
        if not calls or (more and len(records) < leads.MAX_ROWS):
            raise WorkerError('unsafe_resume')
        return admit(owner, worker, connection, scope, records, manifests, execute)
    if calls:
        result['summary'] = summarize(owner, worker, connection, scope, records, manifests)
    return result
