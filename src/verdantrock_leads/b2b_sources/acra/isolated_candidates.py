"""Receipt-bearing ACRA C candidate staging and human evidence review."""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
import json
import sqlite3

from ...lead_collection.contracts import stable_id
from .candidate_schema import REVISION, SCHEMA
from .collection_plan import INDUSTRIES, PRODUCTS
from .observed_binding import COLUMNS, DATASET_ID, MODE, VersionConfidence, digest
from .pinned_csv_evidence import CleanupRejected, prune_expired
from .rights_revisions import RightsError


FILENAME = 'acra-c-pilot-candidates.sqlite3'
DATA_ROOT = Path(__file__).resolve().parents[4] / 'data'
DECISIONS = {'evidence_usable', 'rejected', 'needs_supplement', 'undo'}
RETENTION_KINDS = ('metadata', 'csv', 'candidate', 'review', 'candidate_receipt', 'source_snapshot', 'audit')


class CandidateError(ValueError):
    def __init__(self, code, status=409):
        self.code, self.status = code, status
        super().__init__(code)


def timestamp(value):
    return value.astimezone(timezone.utc).isoformat(timespec='microseconds')


def json_text(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'))


def expiry_policy(ceiling, requested=None):
    requested = requested or {}
    if set(requested)-set(RETENTION_KINDS):
        raise CandidateError('candidate_retention_invalid')
    if 'csv' in requested and requested['csv']<ceiling:
        raise CandidateError('candidate_retention_invalid')  # The authenticated envelope already carries its deadline.
    return {key:timestamp(min(ceiling,requested.get(key,ceiling))) for key in RETENTION_KINDS}


class CandidateStore:
    def __init__(self, path, *, clock=None, require_revision=None, observed_seal=None, admitted_revisions=None):
        self.path = Path(path).absolute()
        self.clock = clock or (lambda:datetime.now(timezone.utc))
        self.require_revision = require_revision
        self.observed_seal = observed_seal
        self.admitted_revisions = admitted_revisions
        if self.path.name!=FILENAME or self.path.resolve()!=self.path or not self.path.is_file():
            raise CandidateError('candidate_store_unavailable',503)

    def _check_revision(self, revision=None):
        if self.require_revision:
            try:
                return self.require_revision(revision)
            except RightsError as error:
                raise CandidateError(str(error),403) from None
        if self.path.is_relative_to(DATA_ROOT.resolve()):
            raise CandidateError('acra_candidate_rights_unverified',403)

    @contextmanager
    def connect(self, *, write=False, expiry_cleanup=False, defer_cache_spill=False):
        sealed = write and self.path.is_relative_to(DATA_ROOT.resolve())
        if sealed:
            from .observed_stores import ObservedStoreSeal

            if type(self.observed_seal) is not ObservedStoreSeal or self.path!=self.observed_seal.candidate:
                raise CandidateError('candidate_store_read_only',403)
            if not expiry_cleanup:
                self._check_revision()
        connection=sqlite3.connect(self.path.as_uri()+('?mode=rw' if write else '?mode=ro'),uri=True,timeout=5)
        connection.row_factory=sqlite3.Row
        connection.execute('PRAGMA foreign_keys=ON')
        try:
            if not write:
                # Candidate projections must not spill into the system temp directory.
                connection.execute('PRAGMA temp_store=MEMORY')
            if write:
                connection.execute('PRAGMA secure_delete=ON')
                if defer_cache_spill:
                    # Scope checks reopen the database before commit. Keep the
                    # rollback-journal lock shared with readers until then.
                    connection.execute('PRAGMA cache_spill=OFF')
                connection.execute('BEGIN IMMEDIATE')
                if sealed:
                    self.observed_seal.check_candidate(connection,self.path)
            yield connection
            if write:connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    @classmethod
    def initialize_fixture(cls, path, *, clock=None):
        store=cls(path,clock=clock)
        with store.connect(write=True) as con:
            if store.installed(con):return store
            if any(con.execute(f'SELECT 1 FROM {name} LIMIT 1').fetchone() for name in (
                'companies','acra_candidates','acra_observations','acra_actions','review_queue','review_actions')):
                raise CandidateError('candidate_fixture_must_be_empty')
            for statement in SCHEMA:con.execute(statement)
            con.execute('INSERT INTO acra_c_candidate_schema VALUES(?,?)',(REVISION,str(uuid4())))
        return store

    def installed(self, con=None):
        if con is None:
            with self.connect() as connection:return self.installed(connection)
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='acra_c_candidate_schema'").fetchone():
            return None
        row=con.execute('SELECT revision,authority_id FROM acra_c_candidate_schema').fetchone()
        if not row or row['revision']!=REVISION:raise CandidateError('candidate_schema_unknown',503)
        return row['authority_id']

    def receipt(self, execution_id, *, con=None):
        if con is None:
            with self.connect() as connection:return self.receipt(execution_id,con=connection)
        row=con.execute('SELECT body FROM acra_c_candidate_receipts WHERE execution_id=?',(execution_id,)).fetchone()
        if not row:return None
        return self._decode_receipt(execution_id, row[0])

    def _decode_receipt(self, execution_id, body):
        receipt=json.loads(body)
        if receipt['execution_id']!=execution_id or self._receipt_id(receipt)!=receipt['receipt_id']:
            raise CandidateError('candidate_receipt_unknown')
        return receipt

    @staticmethod
    def _receipt_id(value):
        return digest({key:item for key,item in value.items() if key!='receipt_id'})

    def accept(self, flow, result, raw, proof, *, requested_retention=None):
        """Validate evidence outside the lock, then use Worker -> target lock order."""
        snapshot, source = result['snapshot'],result['source_receipt']
        self._check_revision(snapshot['rights_grant_revision'])
        original = self.receipt(flow.identity)
        if original:
            self._matches(original,snapshot,source)
            if sha256(raw).hexdigest()!=original['csv_sha256']:
                raise CandidateError('candidate_execution_conflict')
            return original
        now=flow.clock()
        flow.check_scope()
        flow.rights.require_current(now)
        trace=flow.mapped()
        canonical_ids=[r['usage_id'] for r in trace]
        snapshot_body={k:v for k,v in snapshot.items() if k!='binding_sha256'}
        collection = getattr(flow, 'collection', None)
        dataset_id = collection.dataset.dataset_id if collection else DATASET_ID
        mode = flow.mode if collection else MODE
        if (snapshot['version_confidence']!=VersionConfidence.OBSERVED
                or result['comparison'] not in {'identical','serialization_only'}
                or snapshot['dataset_id']!=dataset_id or source['dataset_id']!=dataset_id
                or snapshot['execution_id']!=flow.identity
                or snapshot['operation_id']!=flow.pilot.operation_id or snapshot['plan_id']!=flow.pilot.plan_id
                or snapshot['owner_scope_sha256']!=flow.owner_hash or snapshot['worker_scope_sha256']!=flow.pilot.worker_scope
                or snapshot['rights_grant_revision']!=flow.scope['rights_revision']
                or source['receipt_id']!=self._receipt_id(source)
                or source['snapshot_id']!=snapshot['snapshot_id'] or source['binding_sha256']!=snapshot['binding_sha256']
                or source['usage_ids']!=canonical_ids or any(not r['acknowledged'] for r in trace)
                or snapshot['binding_sha256']!=digest(dict(mode=mode,snapshot=snapshot_body,usage=canonical_ids))
                or not flow.file_settled() or proof['usage_id']!=snapshot['usage_id']
                or proof['file_call_id']!=snapshot['file_call_id'] or proof['csv_sha256']!=snapshot['csv_sha256']
                or snapshot['csv_size_bytes']!=len(raw)):
            raise CandidateError('candidate_evidence_mismatch')
        if sha256(raw).hexdigest()!=snapshot['csv_sha256']:raise CandidateError('candidate_evidence_mismatch')
        rows=flow.screen_csv(raw,proof)
        if len(rows)!=snapshot['row_count']:raise CandidateError('candidate_evidence_mismatch')
        policy=getattr(flow,'retention_deadlines',None)
        layered=policy(datetime.fromisoformat(proof['downloaded_at'])) if policy else None
        if layered:
            retention={key:timestamp(value) for key,value in layered.items()}
            if retention['csv']!=timestamp(datetime.fromisoformat(proof['retention_until'])):
                raise CandidateError('candidate_retention_invalid')
        else:
            cutoff=min(flow.pilot.expires_at,flow.rights.grant.expires_at,datetime.fromisoformat(proof['retention_until']))
            retention=expiry_policy(cutoff,requested_retention)
        if min(retention.values())<=timestamp(now):raise CandidateError('candidate_expired',410)
        record={key:snapshot[key] for key in ('execution_id','operation_id','snapshot_id','binding_sha256',
            'file_call_id','usage_id','rights_grant_revision','owner_scope_sha256','worker_scope_sha256',
            'full_schema_sha256','csv_sha256','version_confidence')}
        record.update(source_receipt_id=source['receipt_id'],candidate_count=len(rows),received_at=timestamp(now),
                      committed=True,retention=retention,
                      source_url=f'https://data.gov.sg/datasets/{dataset_id}/view',
                      licence_url=flow.rights.grant.license_url)
        if collection:
            if (source['synthetic']!= (not flow.pilot.live) or snapshot['batch_id']!=str(collection.batch_id)
                    or (snapshot['shard'],snapshot['code'],snapshot['side'])
                    != (collection.dataset.shard,collection.code,collection.side)):
                raise CandidateError('candidate_evidence_mismatch')
            record.update({k:snapshot[k] for k in ('dataset_id','batch_id','shard','code','side')})
        return self._commit_observations(flow.context, record, rows, track_matches=bool(collection))

    def accept_identity(self, context, scope, registry, *, rows, evidence):
        """Publish only the checked nine-field JSON projection from the exact-query Worker."""
        from ...worker.acra_identity_lookup import verify_identity_proof
        from ...lead_collection.contracts import fingerprint

        verify_identity_proof(context, evidence)
        binding=registry.binding
        revision=scope.require_data_rights(registry)
        if (str(self.path)!=binding['candidate'] or self.installed()!=binding['candidate_authority']
                or str(context.service.authority_id)!=binding['worker_authority']
                or evidence['dataset_id']!=scope.dataset.dataset_id
                or evidence['execution_id']!=context.execution_id
                or evidence['rights_revision']!=revision.revision_id
                or evidence['scope_sha256']!=fingerprint(scope.model_dump(mode='json'))
                or evidence['candidate_projection_sha256']!=fingerprint(rows)
                or evidence['row_count']!=len(rows) or len(rows)>1):
            raise CandidateError('candidate_evidence_mismatch')
        self._check_revision(revision.revision_id)
        previous=self.receipt(context.execution_id)
        if previous:
            if previous['source_receipt_id']!=evidence['source_receipt_id'] or previous['response_sha256']!=evidence['response_sha256']:
                raise CandidateError('candidate_execution_conflict')
            return previous
        now=context.service.clock()
        retention={key:timestamp(value) for key,value in revision.deadlines(now).items()}
        if min(retention.values())<=timestamp(now):raise CandidateError('candidate_expired',410)
        record=dict(execution_id=context.execution_id, snapshot_id=stable_id('acra-datastore-observation',context.execution_id),
            dataset_id=scope.dataset.dataset_id, shard=scope.dataset.shard, code=scope.industry.code, side=scope.industry.side,
            binding_sha256=fingerprint(evidence), response_sha256=evidence['response_sha256'],
            metadata_sha256=evidence['metadata_sha256'], projection_schema_sha256=evidence['projection_sha256'],
            source_receipt_id=evidence['source_receipt_id'], rights_grant_revision=revision.revision_id,
            usage_id=evidence['datastore_usage_id'], version_confidence='datastore_identity_observed',
            source_url=f'https://data.gov.sg/datasets/{scope.dataset.dataset_id}/view',
            licence_url=revision.rights.grant.license_url, raw_file_retained=False,
            candidate_count=len(rows), received_at=timestamp(now), committed=True, retention=retention)
        return self._commit_observations(context, record, rows, track_matches=True, stage_duplicates=False)

    def accept_wide(self, context, flow, rows, evidence):
        """Write matching corporate observations with the directed wide execution's proof."""
        from ...lead_collection.contracts import fingerprint
        from ...worker.acra_wide_projection import MODE as WIDE_MODE, _rights, require_decision, verify_candidate_proof
        from ...worker.contracts import WorkerError
        from .wide_projection import LOCAL_LIVE_COMPANIES

        def verify_authority():
            decision, actor = require_decision(flow.registry, flow.scope, flow.operation)
            if decision != flow.decision or actor != flow.approver or not decision['candidate_writes']:
                raise WorkerError('authorization_scope')
            return _rights(flow.registry, flow.scope, decision['rights_revision'])

        revision = verify_authority()
        verify_candidate_proof(context, evidence, rows)
        snapshot, source = evidence['snapshot'], evidence['source_receipt']
        dataset = flow.scope.schema_profile.dataset
        binding = flow.registry.binding
        matched = {(query.side, query.code) for query in flow.scope.queries}
        permitted = all(set(row) == set(COLUMNS) and all(row[field] == value for field, value in LOCAL_LIVE_COMPANIES.items())
            and any((side, row[f'{side}_ssic_code']) in matched for side in ('primary', 'secondary')) for row in rows)
        unsigned = {key: item for key, item in snapshot.items() if key != 'binding_sha256'}
        if (not permitted or len({row['uen'] for row in rows}) != len(rows)
                or str(self.path) != binding['candidate'] or self.installed() != binding['candidate_authority']
                or context.service.authority_id != binding['worker_authority']
                or snapshot['execution_id'] != context.execution_id or snapshot['operation_id'] != flow.operation
                or snapshot['dataset_id'] != dataset.dataset_id or snapshot['rights_grant_revision'] != revision.revision_id
                or snapshot['owner_scope_sha256'] != flow.decision['scope_sha256']
                or source['receipt_id'] != fingerprint({key: item for key, item in source.items() if key != 'receipt_id'})
                or source['snapshot_id'] != snapshot['snapshot_id'] or source['binding_sha256'] != snapshot['binding_sha256']
                or snapshot['binding_sha256'] != fingerprint(dict(mode=WIDE_MODE, snapshot=unsigned,
                    usage=source['usage_ids'], decision=fingerprint(flow.decision)))):
            raise CandidateError('candidate_evidence_mismatch')
        self._check_revision(revision.revision_id)
        original = self.receipt(context.execution_id)
        if original:
            self._matches(original, snapshot, source)
            return original
        now = context.service.clock()
        deadlines = revision.deadlines(datetime.fromisoformat(snapshot['downloaded_at']))
        ceiling = datetime.fromisoformat(flow.decision['candidate_scope']['content_until'])
        retention = {key: timestamp(min(ceiling, value) if key != 'audit' else value) for key, value in deadlines.items()}
        if retention['source_snapshot'] != timestamp(datetime.fromisoformat(snapshot['evidence_expiry_at'])):
            raise CandidateError('candidate_retention_invalid')
        if min(retention.values()) <= timestamp(now):
            raise CandidateError('candidate_expired', 410)
        record = {key: snapshot[key] for key in ('execution_id','operation_id','snapshot_id','binding_sha256',
            'dataset_id','shard','batch_id','file_call_id','usage_id','rights_grant_revision','owner_scope_sha256',
            'worker_scope_sha256','full_schema_sha256','csv_sha256','version_confidence')}
        record.update(source_receipt_id=source['receipt_id'], candidate_count=len(rows), received_at=timestamp(now),
            committed=True, retention=retention, industry_queries=flow.decision['candidate_scope']['queries'],
            source_url=f'https://data.gov.sg/datasets/{dataset.dataset_id}/view',
            licence_url=revision.rights.grant.license_url, raw_file_retained=False)
        return self._commit_observations(context, record, rows, track_matches=True, stage_duplicates=False,
                                         verify_scope=verify_authority)

    def _commit_observations(self, context, record, rows, *, track_matches, stage_duplicates=True, verify_scope=None):
        """Commit a validated source projection with the existing worker-first lock order."""
        from ...worker.contracts import WorkerError

        service=context.service
        execution=context.execution_id
        if execution!=record['execution_id'] or record['candidate_count']!=len(rows):
            raise CandidateError('candidate_evidence_mismatch')
        authority=self.installed()
        if not authority:raise CandidateError('candidate_store_unavailable',503)
        # A crash without a receipt after this intent is deliberately UNKNOWN.
        with service.store.queue_write('checkpoint') as worker:
            service._checked(worker,execution,context.token)
            prior=worker.execute("SELECT step_key FROM worker_steps WHERE run_id=? AND step_key LIKE 'candidate-intent:%'",
                                 (execution,)).fetchone()
            if prior:raise WorkerError('unsafe_resume')
            worker.execute('INSERT INTO worker_steps VALUES(?,?,?,?)',
                           (execution,'candidate-intent:'+authority,'{"step":1}',0))
        with service.store.queue_write('checkpoint') as worker:
            service._checked(worker,execution,context.token)
            with self.connect(write=True, defer_cache_spill=True) as target:
                if self.installed(target)!=authority:raise WorkerError('unsafe_resume')
                matches={}
                if track_matches:
                    matches = {row['uen']: self._observe_match(target,row,record,same_rights=not stage_duplicates)
                               for row in rows}
                    record['quality'] = dict(new=sum(v=='new' for v in matches.values()),
                                             duplicate=sum(v=='duplicate' for v in matches.values()),
                                             conflict=sum(v=='conflict' for v in matches.values()),
                                             updated=sum(v=='new_observation' for v in matches.values()))
                record['receipt_id']=self._receipt_id(record)
                target.execute('INSERT INTO acra_c_candidate_receipts VALUES(?,?,?,?)',
                               (execution,record['receipt_id'],record['binding_sha256'],json_text(record)))
                for row in rows:
                    match=matches.get(row['uen'])
                    if stage_duplicates or match!='duplicate':
                        self._stage(target,record,row,match)
                service._checked(worker,execution,context.token)
                if verify_scope:
                    verify_scope()
                self._check_revision(record['rights_grant_revision'])
                if timestamp(service.clock())>=min(record['retention'].values()):raise CandidateError('candidate_expired',410)
        return self.receipt(execution)

    @staticmethod
    def _matches(receipt,snapshot,source):
        for key in ('execution_id','operation_id','snapshot_id','binding_sha256','file_call_id','usage_id'):
            if receipt[key]!=snapshot[key]:raise CandidateError('candidate_execution_conflict')
        if receipt['source_receipt_id']!=source['receipt_id']:raise CandidateError('candidate_execution_conflict')

    def _observe_match(self, con, fields, receipt, *, same_rights=False):
        candidate=con.execute('SELECT id FROM acra_candidates WHERE uen=?',(fields['uen'],)).fetchone()
        if not candidate:
            return 'new'
        prior=con.execute("""SELECT o.dto_json,json_extract(r.body,'$.rights_grant_revision') FROM acra_c_candidate_cases c
            JOIN acra_observations o ON o.id=c.observation_id
            JOIN acra_c_candidate_receipts r ON r.execution_id=c.execution_id
            WHERE c.candidate_id=? AND c.content_expires_at>?
            ORDER BY c.received_at DESC,c.id""",(candidate[0],receipt['received_at']))
        wide=bool(receipt.get('industry_queries'))
        cross_source_conflict=False
        for row in prior:
            same_revision=row[1]==receipt['rights_grant_revision']
            if same_rights and not same_revision and not wide:
                continue
            try:
                self._check_revision(row[1])
            except CandidateError:
                continue
            identical=json.loads(row[0])==fields
            if same_revision or not same_rights:
                return 'duplicate' if identical else 'conflict'
            cross_source_conflict |= not identical
        return 'conflict' if cross_source_conflict else 'new_observation'

    def _stage(self, con, receipt, fields, match=None):
        at=receipt['received_at']; uen=fields['uen']
        current=con.execute('SELECT id FROM acra_candidates WHERE uen=?',(uen,)).fetchone()
        candidate=current[0] if current else str(uuid4())
        if not current:
            con.execute("""INSERT INTO acra_candidates
                (id,uen,dto_json,rights_json,assessment_json,suspected_links_json,status,industry_confirmation,
                 production_confirmation,factory_confirmation,sales_approval,created_at,last_seen_at)
                VALUES(?,?,'{}','{}','{}','[]','staged','unknown','unknown','unknown','pending',?,?)""",
                (candidate,uen,at,at))
        review=stable_id('acra-c-candidate-case',receipt['execution_id'],candidate)
        observation=str(uuid4())
        evidence=dict(snapshot_id=receipt['snapshot_id'],source_receipt_id=receipt['source_receipt_id'])
        if match is not None:
            evidence['registration_match']=match
        con.execute("""INSERT INTO review_queue(id,source_provider,source_record_id,reason,evidence_json,status,created_at)
            VALUES(?, 'sg_acra', ?, 'isolated_registry_observation', ?, 'pending', ?)""",
            (review,review,json_text(evidence),at))
        con.execute("""INSERT INTO acra_observations(id,candidate_id,fingerprint,dto_json,rights_json,assessment_json,observed_at)
            VALUES(?,?,?,?,?,'{}',?)""",
            (observation,candidate,digest(dict(review=review,fields=fields)),json_text(fields),
             json_text({'rights_grant_revision':receipt['rights_grant_revision']}),at))
        con.execute('INSERT INTO acra_c_candidate_cases VALUES(?,?,?,?,?,?,?,?)',
            (review,candidate,receipt['execution_id'],observation,at,receipt['retention']['candidate'],
             receipt['retention']['review'],'0'))
        self._action(con,candidate,'received','worker','registry_observation',{},dict(case_id=review),at)

    @staticmethod
    def _action(con,candidate,action,actor,reason,before,after,at):
        identity=str(uuid4())
        con.execute("""INSERT INTO acra_actions(id,candidate_id,action,actor,reason,before_json,after_json,created_at)
            VALUES(?,?,?,?,?,?,?,?)""",(identity,candidate,action,actor,reason,json_text(before),json_text(after),at))
        return identity

    def _visible_cases(self):
        where=["c.observation_id IS NOT NULL","c.content_expires_at>?"]
        args=[timestamp(self.clock())]
        rights=self.admitted_revisions() if self.admitted_revisions else None
        legacy=self._check_revision() if rights is None else None
        rights=tuple(rights) if rights is not None else (legacy,) if legacy else None
        if rights:
            where.append("json_extract(r.body,'$.rights_grant_revision') IN ("+', '.join('?' for _ in rights)+')')
            args.extend(rights)
        elif rights == ():
            where.append('0')
        return where, args, rights, legacy

    def _recheck_visible_revisions(self, rights, legacy):
        if self.admitted_revisions:
            if set(rights)!=set(self.admitted_revisions()):
                raise CandidateError('acra_candidate_rights_unverified',403)
        else:
            self._check_revision(legacy)

    def workbench_counts(self):
        where, args, rights, legacy = self._visible_cases()
        with self.connect() as con:
            count, pending = con.execute("""SELECT COUNT(DISTINCT c.candidate_id),
                COUNT(CASE WHEN q.status IN ('pending','needs_supplement') THEN 1 END)
                FROM acra_c_candidate_cases c JOIN review_queue q ON q.id=c.id
                JOIN acra_observations o ON o.id=c.observation_id
                JOIN acra_c_candidate_receipts r ON r.execution_id=c.execution_id
                WHERE """+' AND '.join(where),args).fetchone()
        self._recheck_visible_revisions(rights, legacy)
        return count, pending

    def list(self, *, status=None, since=None, shard='C', batch_id=None, code=None, uen=None,
             name=None, product=None, side=None, limit=30, offset=0):
        if (product and product not in PRODUCTS) or (side and side not in ('primary','secondary')):
            raise CandidateError('candidate_scope_invalid',422)
        where, args, rights, legacy = self._visible_cases()
        if rights == ():
            return dict(items=[],next_offset=None)
        if status:where.append('q.status=?');args.append(status)
        if since:where.append('c.received_at>=?');args.append(timestamp(since))
        if shard:
            if shard!='Others' and not (len(shard)==1 and 'A'<=shard<='Z'):
                raise CandidateError('candidate_scope_invalid',422)
            where.append("coalesce(json_extract(r.body,'$.shard'),'C')=?");args.append(shard)
        if batch_id:where.append("json_extract(r.body,'$.batch_id')=?");args.append(batch_id)
        scope = """coalesce(json_extract(r.body,'$.industry_queries'),json_array(json_object(
             'code',coalesce(json_extract(r.body,'$.code'),'23951'),
             'side',coalesce(json_extract(r.body,'$.side'),'primary'))))"""
        codes = [code] if code else list(INDUSTRIES)
        if product:
            codes = [key for key in codes if key in INDUSTRIES and product in INDUSTRIES[key][2]]
        if code or product or side:
            where.append(f"""EXISTS (SELECT 1 FROM json_each({scope}) match
                WHERE json_extract(match.value,'$.code') IN (SELECT value FROM json_each(?))
                AND (? IS NULL OR json_extract(match.value,'$.side')=?)
                AND json_extract(match.value,'$.code')=CASE json_extract(match.value,'$.side')
                    WHEN 'primary' THEN json_extract(o.dto_json,'$.primary_ssic_code')
                    WHEN 'secondary' THEN json_extract(o.dto_json,'$.secondary_ssic_code') END)""")
            args.extend([json_text(codes),side,side])
        if uen:
            where.append("a.uen=?");args.append(uen)
        if name and name.strip():
            where.append("instr(acra_casefold(json_extract(o.dto_json,'$.entity_name')),?)>0")
            args.append(name.strip().casefold())
        with self.connect() as con:
            con.create_function('acra_casefold', 1, lambda value: value.casefold() if value else '',
                                deterministic=True)
            rows=con.execute(f"""SELECT c.id,c.received_at,c.content_expires_at,q.status,o.dto_json,
                       coalesce(json_extract(r.body,'$.shard'),'C') AS shard,
                       json_extract(r.body,'$.batch_id') AS batch_id,
                       json_extract(q.evidence_json,'$.registration_match') AS registration_match,
                       json_extract(r.body,'$.version_confidence') AS version_confidence,
                       {scope} AS industry_queries
                     FROM acra_c_candidate_cases c JOIN review_queue q ON q.id=c.id
                     JOIN acra_candidates a ON a.id=c.candidate_id
                     JOIN acra_observations o ON o.id=c.observation_id
                     JOIN acra_c_candidate_receipts r ON r.execution_id=c.execution_id
                     WHERE """+' AND '.join(where)+' ORDER BY c.received_at DESC,c.id LIMIT ? OFFSET ?',
                     (*args,limit+1,offset)).fetchall()
        items=[]
        for row in rows[:limit]:
            f=json.loads(row['dto_json'])
            matches = [query for query in json.loads(row['industry_queries'])
                       if query['side'] in ('primary','secondary') and f[f"{query['side']}_ssic_code"] == query['code']]
            products = [product for product in PRODUCTS if any(
                match['code'] in INDUSTRIES and product in INDUSTRIES[match['code']][2] for match in matches)]
            items.append({k:row[k] for k in ('id','received_at','content_expires_at','status','version_confidence',
                                             'shard','batch_id','registration_match')}
                         |dict(name=f['entity_name'],uen=f['uen'],ssic=f['primary_ssic_code'],
                               industry_matches=matches,product_matches=products))
        self._recheck_visible_revisions(rights,legacy)
        return dict(items=items,next_offset=offset+limit if len(rows)>limit else None)

    def fusion_observations(self, *, limit, enterprise_ids=(), case_ids=(), legal_name=None):
        """Read registration evidence with one rights snapshot and a final recheck."""
        where, args, rights, legacy = self._visible_cases()
        selections = []
        if enterprise_ids:
            selections.append("acra_enterprise_id(a.uen) IN (SELECT value FROM json_each(?))")
            args.append(json_text(sorted(enterprise_ids)))
        if case_ids:
            selections.append("c.id IN (SELECT value FROM json_each(?))")
            args.append(json_text(sorted(case_ids)))
        if legal_name is not None:
            from ...cleaning import normalize_match_text

            normalized_name = normalize_match_text(legal_name)
            if not normalized_name:
                return [], False
            selections.append("acra_legal_name(json_extract(o.dto_json,'$.entity_name'))=?")
            args.append(normalized_name)
        if selections:
            where.append('('+' OR '.join(selections)+')')
        elif limit is None:
            return [], False
        with self.connect() as con:
            if legal_name is not None:
                con.create_function('acra_legal_name', 1, normalize_match_text, deterministic=True)
            if enterprise_ids:
                con.create_function('acra_enterprise_id', 1,
                    lambda uen:stable_id('registered_entity','SG-ACRA',uen), deterministic=True)
            rows = con.execute("""SELECT c.id,c.execution_id,c.received_at,c.content_expires_at,c.revision,
                   q.status,o.dto_json,r.body AS receipt_body
                   FROM acra_c_candidate_cases c JOIN review_queue q ON q.id=c.id
                   JOIN acra_candidates a ON a.id=c.candidate_id
                   JOIN acra_observations o ON o.id=c.observation_id
                   JOIN acra_c_candidate_receipts r ON r.execution_id=c.execution_id
                   WHERE """+' AND '.join(where)+' ORDER BY c.received_at DESC,c.id LIMIT ?',
                   (*args, -1 if limit is None else limit+1)).fetchall()
        receipts, result = {}, []
        now = timestamp(self.clock())
        for row in rows[:limit]:
            execution = row['execution_id']
            if execution not in receipts:
                receipt = self._decode_receipt(execution, row['receipt_body'])
                if self.require_revision and self.admitted_revisions is None:
                    self._check_revision(receipt['rights_grant_revision'])
                receipts[execution] = receipt
            receipt = receipts[execution]
            deadline=min(row['content_expires_at'],receipt['retention']['source_snapshot'],
                         receipt['retention']['candidate_receipt'])
            if not receipt['committed'] or deadline<=now:
                continue
            result.append(dict(id=row['id'], received_at=row['received_at'], content_expires_at=deadline,
                revision=row['revision'], status=row['status'], fields=json.loads(row['dto_json']),
                shard=receipt.get('shard','C'), source_url=receipt.get('source_url'), snapshot_id=receipt['snapshot_id'],
                rights_revision=receipt['rights_grant_revision']))
        self._recheck_visible_revisions(rights,legacy)
        return result, limit is not None and len(rows)>limit

    def _case(self, con, identity):
        self._check_revision()
        row=con.execute("""SELECT c.*,q.status,json_extract(r.body,'$.rights_grant_revision') AS rights_revision
                         FROM acra_c_candidate_cases c JOIN review_queue q ON q.id=c.id
                         JOIN acra_c_candidate_receipts r ON r.execution_id=c.execution_id
                         WHERE c.id=?""",(identity,)).fetchone()
        if not row:raise CandidateError('candidate_not_found',404)
        self._check_revision(row['rights_revision'])
        if not row['observation_id'] or row['content_expires_at']<=timestamp(self.clock()):
            raise CandidateError('candidate_expired',410)
        return row

    def detail(self, identity, *, can_review=False, include_rights_revision=False):
        with self.connect() as con:
            row=self._case(con,identity)
            f=con.execute('SELECT dto_json FROM acra_observations WHERE id=?',(row['observation_id'],)).fetchone()
            r=self.receipt(row['execution_id'],con=con)
            if not r or not f:raise CandidateError('candidate_receipt_unknown')
            now=timestamp(self.clock())
            review_current=min(row['review_expires_at'],r['retention']['audit'])>now
            history=con.execute("""SELECT id,action,actor,reason,prior_status,new_status,operation_id,created_at
                 FROM review_actions WHERE review_id=? ORDER BY rowid DESC LIMIT 50""",(identity,)).fetchall() if review_current and can_review else []
            evidence_keys=('snapshot_id','source_receipt_id','full_schema_sha256','csv_sha256','version_confidence',
                           'binding_sha256','source_url','licence_url','response_sha256','metadata_sha256',
                           'projection_schema_sha256')
            evidence={k:r[k] for k in evidence_keys if k in r} if r['retention']['source_snapshot']>now else None
            receipt_view={k:r[k] for k in ('receipt_id','committed','candidate_count','received_at')}
            receipt_view['retention']={'csv':r['retention']['csv']}
            receipt_view['raw_file_status']=('not_retained' if r.get('raw_file_retained') is False else
                'expired' if r['retention']['csv']<=now else 'within_retention_window')
            self._check_revision(row['rights_revision'])
            result = dict(id=identity,status=row['status'],revision=row['revision'],fields=json.loads(f[0]),evidence=evidence,
                        candidate_receipt=receipt_view if r['retention']['candidate_receipt']>now else None,
                        review_expires_at=row['review_expires_at'],content_expires_at=row['content_expires_at'],
                        can_review=bool(can_review and review_current and evidence),history=[dict(i) for i in history])
            if include_rights_revision:
                result['rights_revision']=row['rights_revision']
            return result

    def review(self, identity, actor, operation, revision, decision, reason, *, authorized):
        if not authorized:raise CandidateError('acra_review_forbidden',403)
        reason=reason.strip()
        if decision not in DECISIONS or not 1<=len(reason)<=1000:
            raise CandidateError('acra_review_invalid',422)
        at=timestamp(self.clock())
        command=digest(dict(case=identity,actor=actor,revision=revision,decision=decision,reason=reason))
        with self.connect(write=True) as con:
            row=self._case(con,identity)
            if row['review_expires_at']<=at:raise CandidateError('candidate_review_expired',410)
            prior=con.execute('SELECT * FROM review_actions WHERE operation_id=?',(operation,)).fetchone()
            if prior:
                if prior['evidence_note']!=command or prior['review_id']!=identity or prior['actor']!=actor:
                    raise CandidateError('candidate_review_conflict')
                return self._review_receipt(prior,replayed=True)
            if row['revision']!=revision:raise CandidateError('candidate_review_conflict')
            last=con.execute('SELECT * FROM review_actions WHERE id=? AND review_id=?',(revision,identity)).fetchone()
            if decision=='undo' and (not last or last['action']=='undo'):
                raise CandidateError('candidate_review_conflict')
            next_state=last['prior_status'] if decision=='undo' else decision
            receipt=self.receipt(row['execution_id'],con=con)
            if not receipt or min(receipt['retention']['source_snapshot'],receipt['retention']['audit'])<=at:
                raise CandidateError('candidate_review_expired',410)
            proof=dict(case_id=identity,snapshot_id=receipt['snapshot_id'],source_receipt_id=receipt['source_receipt_id'])
            action=self._action(con,row['candidate_id'],decision,actor,'see_review_action',dict(status=row['status']),
                                {**proof,'status':next_state},at)
            con.execute("""INSERT INTO review_actions
                (id,operation_id,review_id,action,actor,reason,evidence_note,prior_status,new_status,
                 prior_verification_json,new_verification_json,reverses_action_id,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",(action,operation,identity,decision,actor,reason,command,row['status'],
                    next_state,'{}',json_text(proof),revision if decision=='undo' else None,at))
            con.execute('UPDATE review_queue SET status=? WHERE id=?',(next_state,identity))
            con.execute('UPDATE acra_c_candidate_cases SET revision=? WHERE id=?',(action,identity))
            self._check_revision(row['rights_revision'])
            return self._review_receipt(con.execute('SELECT * FROM review_actions WHERE id=?',(action,)).fetchone())

    @staticmethod
    def _review_receipt(row, *, replayed=False):
        return dict(action_id=row['id'],revision=row['id'],operation_id=row['operation_id'],candidate_id=row['review_id'],
                    status=row['new_status'],replayed=replayed)

    def review_receipt(self, identity, actor, operation):
        with self.connect() as con:
            case=self._case(con,identity)
            receipt=self.receipt(case['execution_id'],con=con)
            if not receipt:raise CandidateError('candidate_receipt_unknown')
            if min(case['review_expires_at'],receipt['retention']['audit'])<=timestamp(self.clock()):
                raise CandidateError('candidate_review_expired',410)
            row=con.execute('SELECT * FROM review_actions WHERE review_id=? AND actor=? AND operation_id=?',
                            (identity,actor,operation)).fetchone()
            self._check_revision(case['rights_revision'])
            return dict(state='persisted' if row else 'not_found',receipt=self._review_receipt(row,replayed=True) if row else None)

    def cleanup(self, protocol, *, operation_id=None):
        """Explicit maintenance, never a scheduler or a read-side write."""
        if protocol.path.resolve()!=self.path.with_name('acra-c-pilot-protocol.sqlite3'):
            raise CandidateError('candidate_scope_invalid')
        now=self.clock(); at=timestamp(now)
        counts=dict(candidate=0,review=0,metadata=0,csv=0)
        errors=[]
        expired_metadata=[]
        operation_id=operation_id or str(uuid4())
        with self.connect(write=True,expiry_cleanup=True) as con:
            existing=con.execute('SELECT counts_json FROM acra_c_retention_events WHERE id=?',(operation_id,)).fetchone()
            if existing:return json.loads(existing[0])
            con.execute('INSERT INTO acra_c_retention_events VALUES(?,?,?,?)',
                        (operation_id,at,'unknown',json_text(dict(status='unknown'))))
            rows=con.execute('SELECT id,candidate_id,observation_id FROM acra_c_candidate_cases WHERE content_expires_at<=? AND observation_id IS NOT NULL',
                             (at,)).fetchall()
            for row in rows:
                con.execute('UPDATE acra_c_candidate_cases SET observation_id=NULL WHERE id=?',(row['id'],))
                con.execute('DELETE FROM acra_observations WHERE id=?',(row['observation_id'],))
                if not con.execute('SELECT 1 FROM acra_observations WHERE candidate_id=?',(row['candidate_id'],)).fetchone():
                    con.execute("UPDATE acra_candidates SET uen=?,dto_json='{}' WHERE id=?",
                                ('expired-'+row['candidate_id'],row['candidate_id']))
                counts['candidate']+=1
            counts['review']=con.execute("""UPDATE review_actions SET reason='',evidence_url=NULL
                WHERE reason<>'' AND review_id IN (
                    SELECT c.id FROM acra_c_candidate_cases c JOIN acra_c_candidate_receipts r USING(execution_id)
                    WHERE c.review_expires_at<=? OR json_extract(r.body,'$.retention.audit')<=?)""",
                (at,at)).rowcount
            for r in con.execute('SELECT body FROM acra_c_candidate_receipts'):
                body=json.loads(r[0])
                if body['retention']['metadata']<=at:expired_metadata.append(body['execution_id'])
        try:
            with protocol.connect(write=True) as con:
                con.execute('PRAGMA secure_delete=ON')
                for row in con.execute('''SELECT m.execution_id,m.phase,m.proof_json,r.scope_json
                    FROM observed_c_metadata m JOIN observed_c_runs r USING(execution_id) WHERE length(m.raw)>0''').fetchall():
                    proof=json.loads(row['proof_json'])
                    if proof.get('retain_until'):
                        expired=datetime.fromisoformat(proof['retain_until'])<=now
                    else:
                        expired=(row['execution_id'] in expired_metadata
                                 or datetime.fromisoformat(json.loads(row['scope_json'])['expires_at'])<=now)
                    if expired:
                        counts['metadata']+=con.execute("UPDATE observed_c_metadata SET raw=x'' WHERE execution_id=? AND phase=?",
                                                        (row['execution_id'],row['phase'])).rowcount
        except sqlite3.Error:
            errors.append('metadata_cleanup_failed')
        try:
            counts['csv']=prune_expired(protocol.path,now=now)
        except CleanupRejected as e:
            counts['csv']=e.receipt['removed_count']
            errors.append(e.receipt['failure'])
        result=dict(counts=counts,errors=errors,status='partial' if errors else 'completed')
        with self.connect(write=True,expiry_cleanup=True) as con:
            con.execute('UPDATE acra_c_retention_events SET code=?,counts_json=? WHERE id=?',
                        (result['status'],json_text(result),operation_id))
        return result
