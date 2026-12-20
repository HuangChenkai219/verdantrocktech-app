"""Read current, audited Owner projection decisions for Singapore website facts."""

import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from ..api.auth import ApiError
from ..b2b_sources.models import FieldFact, RightsGrant
from ..cleaning import normalize_match_text
from ..lead_collection.bridges import session_at
from ..lead_collection.contracts import fingerprint, stable_id
from ..lead_collection.errors import LeadError
from ..lead_collection.formal_leads import AdmissionField
from ..models import Company
from .fusion import WebsiteAdmissionProposal, WebsiteCollectionScope, WebsiteProjectionPermission, project_website_evidence
from .models import WebsitePermission
from . import website_retention


RIGHTS = 'fusion_website_projection_review'
REVIEW = 'fusion_website_projection_reviewed'
COLLECTION = 'fusion_website_collection_decision'
COLLECTION_REVIEW = 'fusion_website_collection_reviewed'
FORMAL_REFERENCE = 'third_party_formal_website:'
CANDIDATE_REFERENCE = 'third_party_registry_candidate_website:'
FORMAL_EVIDENCE_DB = 'sg-formal-website-evidence.sqlite3'


def current_formal_website_name(row, enterprise_id):
    if (row.get('id') == stable_id('formal_sales_lead', enterprise_id)
            and row.get('enterprise_id') == enterprise_id and row.get('country_code') == 'SG'
            and row.get('state') in {'prospect', 'converted'} and row.get('blocked_reason') is None):
        return row.get('name')
    return None


class WebsiteEvidenceAccess:
    """A projection decision can never authorize transport or a CRM write."""

    def __init__(self, management, database, *, verify_owner, clock=None, formal_subject=None, retention_ready=None,
                 candidate_subject=None):
        self.management = management
        self.database = database
        self.verify_owner = verify_owner
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.formal_subject = formal_subject
        self.candidate_subject = candidate_subject
        self.retention_ready = retention_ready

    @property
    def formal_database(self):
        return self.management.path.parent / FORMAL_EVIDENCE_DB

    @staticmethod
    def _isolated_scope(scope):
        return scope.permission.grant.contract_reference.startswith((FORMAL_REFERENCE, CANDIDATE_REFERENCE))

    def database_for(self, scope):
        return self.formal_database if self._isolated_scope(scope) else self.database

    def _isolated_name(self, enterprise_id, expected, *, registry_candidate=False):
        subject = self.candidate_subject if registry_candidate else self.formal_subject
        name = subject(enterprise_id) if subject is not None else None
        if not name or not normalize_match_text(expected) or normalize_match_text(name) != normalize_match_text(expected):
            raise ValueError('website_formal_identity_unavailable')
        return expected

    def _check_isolated_name(self, scope, expected):
        return self._isolated_name(scope.enterprise_id, expected,
            registry_candidate=scope.permission.grant.contract_reference.startswith(CANDIDATE_REFERENCE))

    def _require_formal_database(self):
        from ..worker.store import protect

        path = self.formal_database
        protect(path)
        if path.resolve() != path or not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError('website_projection_scope')
        if any(Path(str(path) + suffix).exists() for suffix in ('-wal', '-shm')):
            raise ValueError('website_retention_cleanup_required')

    def _require_retention_ready(self):
        if self.retention_ready is not None and not self.retention_ready():
            raise ValueError('website_retention_cleanup_required')

    def _prepare_formal_database(self):
        from sqlalchemy import create_engine
        from ..models import Base
        from ..worker.store import protect

        path = self.formal_database
        protect(path)
        if not path.exists():
            # Publish the database only after the schema closes. A stopped initializer
            # cannot leave a partial database at the name used by admission.
            with NamedTemporaryFile(prefix='.sg-formal-website-', suffix='.sqlite3',
                                    dir=path.parent, delete=False) as handle:
                pending = Path(handle.name)
            try:
                engine = create_engine('sqlite:///' + pending.as_posix(), hide_parameters=True)
                try:
                    Base.metadata.create_all(engine)
                finally:
                    engine.dispose()
                website_retention.initialize(pending)
                try:
                    os.link(pending, path)
                except FileExistsError:
                    pass
            finally:
                pending.unlink(missing_ok=True)
        self._require_formal_database()

    def _formal_revisions(self, now):
        revisions = {}
        seen = set()
        with self.management.connect() as con:
            for row in con.execute('SELECT * FROM objects WHERE kind=? ORDER BY rowid DESC', (RIGHTS,)):
                value = json.loads(row['value'])
                scope = WebsiteCollectionScope.model_validate(value['scope'])
                grant = scope.permission.grant
                key = (scope.enterprise_id, grant.dataset_id)
                if key in seen:
                    continue
                seen.add(key)
                digest = fingerprint(dict(action=REVIEW, target=None, revision=None, payload=value))
                if (self._isolated_scope(scope) and row['revision'] == 0 and row['owner'] == grant.reviewer
                        and value['revoked'] is False and grant.expires_at is not None
                        and grant.reviewed_at <= now < grant.expires_at
                        and self._audited(con, row, REVIEW, digest, value)):
                    revisions[key] = row['id']
        return revisions

    def sweep_formal_retention(self):
        path = self.formal_database
        try:
            if not path.exists() and not path.is_symlink():
                return dict(state='ready', purged_sites=0, purged_fields=0)
            self._require_formal_database()
            return website_retention.sweep(path, self.clock(), self._formal_revisions)
        except sqlite3.OperationalError as error:
            if getattr(error, 'sqlite_errorcode', None) in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):
                return dict(state='busy', reason='website_retention_busy')
            return dict(state='blocked', reason='website_retention_cleanup_required')
        except (sqlite3.Error, OSError, ValueError, KeyError, TypeError):
            return dict(state='blocked', reason='website_retention_cleanup_required')

    def _owner(self, con, principal):
        self.management._actor(con, principal, admin=True)
        owner = self.verify_owner(con)
        if not owner or owner['id'] != principal.employee_id or 'SG' not in principal.countries:
            raise ApiError('owner_session_required', 401)

    def admission_subject(self, principal, proposal: WebsiteAdmissionProposal):
        """Check local identity eligibility and proposal bounds without discovery traffic."""
        from .service import EnrichmentService

        try:
            if (str(UUID(proposal.enterprise_id)) != proposal.enterprise_id
                    or not self.clock() < proposal.expires_at <= self.clock() + timedelta(days=90)):
                raise ValueError('website_projection_scope')
            with self.management.connect() as con:
                self._owner(con, principal)
            if proposal.public_company_name is not None:
                self._require_retention_ready()
                return self._isolated_name(proposal.enterprise_id, proposal.public_company_name,
                                           registry_candidate=proposal.registry_candidate is True)
            with session_at(self.database) as session:
                company = EnrichmentService(session).company(proposal.enterprise_id)
                if company.country_code != 'SG':
                    raise ValueError('website_projection_scope')
                return company.company_name
        except (ValueError, TypeError, LeadError):
            raise ApiError('website_projection_scope', 422) from None

    def admit_reviewed_site(self, principal, operation_id, proposal: WebsiteAdmissionProposal, *, worker):
        """Bind a native Owner decision to a local site and an audited collection scope."""
        from .service import EnrichmentService

        try:
            if str(UUID(operation_id)) != operation_id:
                raise ValueError('website_projection_scope')
            self._collection_binding(worker)
        except (ValueError, OSError):
            raise ApiError('website_projection_scope', 422) from None
        with self.management.connect() as con:
            self._owner(con, principal)
            previous = con.execute('SELECT * FROM objects WHERE kind=? AND natural_key=?', (RIGHTS, operation_id)).fetchone()
            if previous:
                value = json.loads(previous['value'])
                scope = WebsiteCollectionScope.model_validate(value['scope'])
                digest = fingerprint(dict(action=REVIEW, target=None, revision=None, payload=value))
                if (previous['revision'] != 0 or previous['owner'] != principal.employee_id or value['revoked'] is not False
                        or scope.enterprise_id != proposal.enterprise_id
                        or scope.permission.grant.contract_reference != proposal.review_basis
                        or not self._audited(con, previous, REVIEW, digest, value)):
                    raise ApiError('website_projection_scope', 409)
                return dict(id=previous['id'], **value)
        name = self.admission_subject(principal, proposal)
        actor = principal.employee_id
        # Keep access, storage and field projection distinct. A local site prepared here
        # has no SG Worker collection or business projection authority until the audit commits.
        try:
            isolated = proposal.public_company_name is not None
            if isolated:
                self._prepare_formal_database()
            database = self.formal_database if isolated else self.database
            with session_at(database, write=True) as session:
                reason = 'Identity evidence: ' + proposal.identity_evidence_url
                if isolated:
                    from sqlalchemy import select
                    company = session.get(Company, proposal.enterprise_id)
                    if company is None:
                        company = Company(internal_id=proposal.enterprise_id, company_name=name,
                                          normalized_name=normalize_match_text(name), country_code='SG')
                        session.add(company)
                        session.flush()
                    self._isolated_name(proposal.enterprise_id, company.company_name,
                                        registry_candidate=proposal.registry_candidate is True)
                    site = session.scalar(select(WebsitePermission).where(
                        WebsitePermission.company_id == company.internal_id, WebsitePermission.website_url == proposal.pages[0]))
                    if site is None:
                        site = WebsitePermission(company_id=company.internal_id, website_url=proposal.pages[0],
                            discovery_provider='manual', identity_status='pending', actor=actor,
                            rights_basis=proposal.review_basis)
                        session.add(site)
                        session.flush()
                    session.connection().exec_driver_sql('INSERT INTO website_retention_sites (site_id,bound_name) '
                        'VALUES (?,?) ON CONFLICT(site_id) DO NOTHING', (site.id, name))
                    service = EnrichmentService(session, owner_website_source=proposal.review_basis)
                else:
                    service = EnrichmentService(session)
                    site = service.add_website(proposal.enterprise_id, proposal.pages[0], 'manual', actor, reason)
                if ('denied' in (site.access_status, site.storage_status) or site.identity_status == 'rejected'
                        or (site.access_status == 'permitted' and site.storage_status == 'permitted'
                            and site.rights_basis != proposal.review_basis)):
                    raise ApiError('website_site_review_conflict', 409)
                if site.identity_status != 'human_confirmed':
                    service.verify_website(site.id, actor, reason)
                if site.rights_basis != proposal.review_basis or (site.access_status, site.storage_status) != ('permitted', 'permitted'):
                    service.permit(site.id, actor, proposal.review_basis, proposal.terms_url)
                site_id = site.id
        except (OSError, ValueError, LeadError):
            raise ApiError('website_projection_scope', 422) from None
        grant = RightsGrant(provider_id='official_website', product_id='company_public_profile', dataset_id=site_id,
            contract_reference=proposal.review_basis, license_url=proposal.terms_url, countries=['SG'],
            identity_kinds=['legal_entity'], fields=list(proposal.fields), commercial_internal='permitted',
            b2b_prospecting='permitted', retention='permitted', crm_storage='denied', csv_export='denied',
            reviewer=actor, reviewed_at=self.clock(), expires_at=proposal.expires_at,
            retention_note=proposal.rights_summary)
        scope = WebsiteCollectionScope(enterprise_id=proposal.enterprise_id, pages=proposal.pages,
            permission=WebsiteProjectionPermission(grant=grant, retention_days=proposal.retain_days))
        return self.review_projection(principal, operation_id, scope)

    def _current_scope(self, con, enterprise_id, website_id, owner_id):
        row = con.execute('''SELECT * FROM objects WHERE kind=?
            AND json_extract(value,'$.scope.enterprise_id')=?
            AND json_extract(value,'$.scope.permission.grant.dataset_id')=? ORDER BY rowid DESC LIMIT 1''',
            (RIGHTS, enterprise_id, website_id)).fetchone()
        if row is None or row['revision'] != 0 or row['owner'] != owner_id:
            raise ValueError('website_collection_rights_required')
        value = json.loads(row['value'])
        scope = WebsiteCollectionScope.model_validate(value['scope'])
        digest = fingerprint(dict(action=REVIEW, target=None, revision=None, payload=value))
        if (not scope.collection_allowed or value['revoked'] is not False
                or not self._audited(con, row, REVIEW, digest, value)):
            raise ValueError('website_collection_rights_required')
        from .service import EnrichmentService

        if self._isolated_scope(scope):
            self._require_retention_ready()
            self._require_formal_database()
        with session_at(self.database_for(scope)) as session:
            if self._isolated_scope(scope):
                company = session.get(Company, enterprise_id)
                if company is None:
                    raise ValueError('website_formal_identity_unavailable')
                self._check_isolated_name(scope, company.company_name)
            else:
                company = EnrichmentService(session).company(enterprise_id)
            scope.check(company, session.get(WebsitePermission, website_id), self.clock())
        return scope, row['id']

    @staticmethod
    def _audited(con, row, action, digest, value):
        command = con.execute('SELECT digest,result FROM commands WHERE actor=? AND operation_id=?',
            (row['owner'], row['natural_key'])).fetchone()
        audit = con.execute("SELECT 1 FROM audit WHERE actor=? AND target=? AND action=? AND result='success'",
            (row['owner'], row['id'], action)).fetchone()
        return (command is not None and audit is not None and command['digest'] == digest
                and json.loads(command['result']) == dict(id=row['id'], **value))

    def _collection_binding(self, worker, *, database=None):
        from ..worker.store import protect

        root = self.management.path.parent
        database = Path(database or self.database).absolute()
        if (worker.path != root / 'worker.sqlite3' or database.parent != root or database == worker.path
                or database == self.management.path
                or database not in {self.database, self.formal_database}):
            raise ValueError('website_collection_scope')
        for path in (worker.path, database, self.management.path):
            protect(path)
            if path.resolve() != path or not path.is_file() or path.stat().st_nlink != 1:
                raise ValueError('website_collection_scope')
        return dict(authority_id=worker.authority_id, worker=str(worker.path), evidence_database=str(database))

    def collection_preview(self, principal, enterprise_id, *, worker):
        """Resolve one current audited site for native review without sending requests."""
        try:
            if str(UUID(enterprise_id)) != enterprise_id:
                raise ValueError('website_collection_scope')
            self._collection_binding(worker)
        except (ValueError, OSError):
            raise ApiError('website_collection_scope', 422) from None
        with self.management.connect() as con:
            self._owner(con, principal)
            rows = con.execute('''SELECT DISTINCT json_extract(value,'$.scope.permission.grant.dataset_id') FROM objects
                WHERE kind=? AND json_extract(value,'$.scope.enterprise_id')=?''', (RIGHTS, enterprise_id)).fetchall()
            eligible = []
            for (website_id,) in rows:
                try:
                    eligible.append(self._current_scope(con, enterprise_id, website_id, principal.employee_id))
                except (ValueError, TypeError, LeadError):
                    continue
        if len(eligible) > 1:
            raise ApiError('website_collection_multiple_sites', 409)
        if not eligible:
            raise ApiError('website_collection_rights_required', 403)
        return eligible[0]

    def collection_cohort(self, principal, *, worker):
        """List current, unambiguous audited sites for a native batch review."""
        self._collection_binding(worker)
        with self.management.connect() as con:
            self._owner(con, principal)
            rows = con.execute('''SELECT DISTINCT json_extract(value,'$.scope.enterprise_id'),
                json_extract(value,'$.scope.permission.grant.dataset_id') FROM objects WHERE kind=? ORDER BY 1,2''',
                (RIGHTS,)).fetchall()
            choices = {}
            for enterprise_id, website_id in rows:
                try:
                    scope = self._current_scope(con, enterprise_id, website_id, principal.employee_id)
                except (ValueError, TypeError, LeadError):
                    continue
                choices.setdefault(enterprise_id, []).append(scope)
        return tuple(items[0] for items in choices.values() if len(items) == 1)

    def collection_receipt(self, principal, enterprise_id, operation_id, *, worker):
        """Authenticate a prior operation without treating readback as new send authority."""
        try:
            if str(UUID(enterprise_id)) != enterprise_id or str(UUID(operation_id)) != operation_id:
                raise ValueError('website_collection_scope')
            self._collection_binding(worker)
        except (ValueError, OSError):
            raise ApiError('website_collection_scope', 422) from None
        with self.management.connect() as con:
            self._owner(con, principal)
            row = con.execute('SELECT * FROM objects WHERE kind=? AND natural_key=?', (COLLECTION, operation_id)).fetchone()
            if row is None:
                return None
            value = json.loads(row['value'])
            try:
                binding = self._collection_binding(worker, database=value['evidence_database'])
            except (KeyError, TypeError, ValueError, OSError):
                raise ApiError('website_collection_scope', 403) from None
            request = {key: value.get(key) for key in ('operation_id', 'enterprise_id', 'website_id', 'scope_sha256', *binding)}
            digest = fingerprint(dict(action=COLLECTION_REVIEW, target=None, revision=None, payload=request))
            if (row['revision'] != 0 or row['owner'] != principal.employee_id or value.get('owner_id') != principal.employee_id
                    or value.get('operation_id') != operation_id or value.get('enterprise_id') != enterprise_id
                    or any(value.get(key) != binding[key] for key in binding)
                    or not self._audited(con, row, COLLECTION_REVIEW, digest, value)):
                raise ApiError('website_collection_scope', 403)
            return dict(id=row['id'], **value)

    def review_collection(self, principal, operation_id, scope, *, worker):
        """Record the separate native Owner decision for one bounded website visit."""
        try:
            if str(UUID(operation_id)) != operation_id:
                raise ValueError('website_collection_scope')
            scope = WebsiteCollectionScope.model_validate(scope.model_dump())
            request = dict(operation_id=operation_id, enterprise_id=scope.enterprise_id,
                website_id=scope.permission.grant.dataset_id, scope_sha256=fingerprint(scope.model_dump(mode='json')),
                **self._collection_binding(worker, database=self.database_for(scope)))
        except (ValueError, OSError) as error:
            raise ApiError('website_collection_scope', 422) from error
        with self.management.connect() as con:
            self._owner(con, principal)

        def work(con, _):
            self._owner(con, principal)
            try:
                current, revision = self._current_scope(con, request['enterprise_id'], request['website_id'],
                                                        principal.employee_id)
                if current != scope:
                    raise ValueError('website_collection_rights_required')
            except (ValueError, LeadError):
                raise ApiError('website_collection_rights_required', 403) from None
            now = self.clock()
            expires = min(now + timedelta(minutes=15), current.permission.grant.expires_at)
            value = dict(**request, source_revision=revision, owner_id=principal.employee_id,
                         issued_at=now.isoformat(), valid_until=expires.isoformat())
            for event in ('UPDATE', 'DELETE'):
                con.execute(f'''CREATE TRIGGER IF NOT EXISTS fusion_website_collection_no_{event.lower()}
                    BEFORE {event} ON objects WHEN OLD.kind='{COLLECTION}'
                    BEGIN SELECT RAISE(ABORT,'website collection review is immutable'); END''')
            row = self.management._insert(con, COLLECTION, principal.employee_id, value, operation_id)
            return dict(id=row['id'], **value)

        return self.management._command(principal, operation_id, None, COLLECTION_REVIEW, None, request, work, admin=True)

    def verify_collection(self, approval, *, worker, con=None):
        """Re-read both immutable decisions and the current site permission at every dispatch."""
        from ..worker.contracts import WorkerError
        from contextlib import nullcontext

        try:
            binding = self._collection_binding(worker, database=approval['evidence_database'])
            with self.management.connect() if con is None else nullcontext(con) as connection:
                row = connection.execute('SELECT * FROM objects WHERE kind=? AND id=?',
                    (COLLECTION, approval['id'])).fetchone()
                if row is None or row['revision'] != 0:
                    raise WorkerError('authorization_missing')
                value = json.loads(row['value'])
                if approval != dict(id=row['id'], **value) or any(value[key] != binding[key] for key in binding):
                    raise WorkerError('authorization_scope')
                expected = {key: value[key] for key in ('operation_id', 'enterprise_id', 'website_id', 'scope_sha256', *binding)}
                digest = fingerprint(dict(action=COLLECTION_REVIEW, target=None, revision=None, payload=expected))
                if row['natural_key'] != value['operation_id'] or not self._audited(connection, row, COLLECTION_REVIEW, digest, value):
                    raise WorkerError('authorization_scope')
                owner = self.verify_owner(connection)
                if not owner or row['owner'] != value['owner_id'] or owner['id'] != value['owner_id']:
                    raise WorkerError('authorization_revoked')
                now = self.clock()
                if not datetime.fromisoformat(value['issued_at']) <= now < datetime.fromisoformat(value['valid_until']):
                    raise WorkerError('authorization_expired')
                scope, revision = self._current_scope(connection, value['enterprise_id'], value['website_id'], value['owner_id'])
                if (str(self.database_for(scope)) != value['evidence_database'] or revision != value['source_revision']
                        or fingerprint(scope.model_dump(mode='json')) != value['scope_sha256']):
                    raise WorkerError('source_rights')
                return scope
        except (ValueError, KeyError, TypeError, LeadError, OSError):
            raise WorkerError('source_rights') from None

    def review_projection(self, principal, key, scope: WebsiteCollectionScope, *, revoke=False):
        """Record an external rights decision through a trusted native command only."""
        try:
            scope = WebsiteCollectionScope.model_validate(scope.model_dump())
            grant = scope.permission.grant
            if (str(UUID(scope.enterprise_id)) != scope.enterprise_id or str(UUID(grant.dataset_id)) != grant.dataset_id
                    or grant.reviewer != principal.employee_id or grant.countries != ['SG']
                    or set(grant.identity_kinds) != {'legal_entity'}
                    or grant.crm_storage == 'permitted' or grant.csv_export == 'permitted'):
                raise ValueError('website_projection_scope')
        except ValueError:
            raise ApiError('website_projection_scope', 422) from None

        payload = dict(scope=scope.model_dump(mode='json'), revoked=revoke)
        with self.management.connect() as con:
            self._owner(con, principal)

        def work(con, _):
            self._owner(con, principal)
            if not revoke:
                try:
                    if self._isolated_scope(scope):
                        self._require_formal_database()
                    with session_at(self.database_for(scope)) as session:
                        company = session.get(Company, scope.enterprise_id)
                        site = session.get(WebsitePermission, grant.dataset_id)
                        if (company is None or grant.reviewed_at.tzinfo is None
                                or grant.expires_at is None or grant.expires_at.tzinfo is None):
                            raise ValueError('website_projection_scope')
                        if self._isolated_scope(scope):
                            self._check_isolated_name(scope, company.company_name)
                        scope.check(company, site, self.clock())
                except (ValueError, LeadError):
                    raise ApiError('website_projection_scope', 422) from None
            for event in ('UPDATE', 'DELETE'):
                con.execute(f'''CREATE TRIGGER IF NOT EXISTS fusion_website_projection_no_{event.lower()}
                    BEFORE {event} ON objects WHEN OLD.kind='{RIGHTS}'
                    BEGIN SELECT RAISE(ABORT,'website projection review is immutable'); END''')
            row = self.management._insert(con, RIGHTS, principal.employee_id, payload, key)
            return dict(id=row['id'], **payload)

        return self.management._command(principal, key, None, REVIEW, None, payload, work, admin=True)

    def project(self, enterprise_id):
        return [field for field, _ in self._project(enterprise_id) if field.field_name != 'address']

    def admission_fields(self, enterprise_id, expected_company_name):
        """Evidence from the independently bound site; destination approval is still required."""
        fields = {'address': 'address', 'industry_category': 'company_type', 'business_role': 'company_type',
                  'phone': 'business_contact', 'email': 'business_contact'}
        observations = []
        for item, review_id in self._project(enterprise_id, expected_company_name=expected_company_name):
            field = fields.get(item.field_name)
            if not field or (field == 'address') != (item.business_location_id is not None):
                continue
            try:
                observations.append(AdmissionField(field=field, source_provider='official_website',
                    evidence_id=item.evidence_id, permission_id=review_id, expires_at=item.expires_at,
                    business_location_id=item.business_location_id,
                    fact=FieldFact(value=item.field_value, source_url=item.source_url, observed_at=item.observed_at,
                        evidence_kind='official_company', source_field=item.field_name,
                        public_business_contact=field=='business_contact')))
            except ValueError:
                continue
        return observations

    def _project(self, enterprise_id, *, expected_company_name=None):
        now = self.clock()
        expected = normalize_match_text(expected_company_name) if expected_company_name is not None else None
        if expected == '':
            return []
        with self.management.connect() as con:
            rows = con.execute('''SELECT * FROM objects WHERE kind=?
                AND json_extract(value,'$.scope.enterprise_id')=? ORDER BY rowid DESC''',
                (RIGHTS, enterprise_id)).fetchall()
            if not rows or not (owner := self.verify_owner(con)):
                return []
            scopes = {}
            seen = set()
            for row in rows:
                try:
                    value = json.loads(row['value'])
                    scope = WebsiteCollectionScope.model_validate(value['scope'])
                    grant = scope.permission.grant
                    if grant.dataset_id in seen:
                        continue
                    # The newest revision controls even if revoked, expired or malformed.
                    seen.add(grant.dataset_id)
                    # Evidence limited to an already-formal lead cannot qualify that lead.
                    if expected is not None and grant.contract_reference.startswith(FORMAL_REFERENCE):
                        continue
                    if (row['revision'] != 0 or row['owner'] != owner['id'] or value['revoked'] is not False
                            or grant.reviewer != owner['id'] or grant.expires_at is None
                            or not grant.reviewed_at <= now < grant.expires_at):
                        continue
                    command = con.execute('SELECT digest,result FROM commands WHERE actor=? AND operation_id=?',
                        (row['owner'], row['natural_key'])).fetchone()
                    audited = con.execute("SELECT 1 FROM audit WHERE target=? AND actor=? AND action=? AND result='success'",
                        (row['id'], row['owner'], REVIEW)).fetchone()
                    if (command and audited and json.loads(command['result']) == dict(id=row['id'], **value)
                            and command['digest'] == fingerprint(dict(action=REVIEW, target=None, revision=None, payload=value))):
                        scopes[grant.dataset_id] = (scope,row['id'])
                except (KeyError, TypeError, ValueError):
                    return []
            if not scopes:
                return []
            observations = []
            for database in {self.database_for(scope) for scope,_ in scopes.values()}:
                try:
                    if database == self.formal_database:
                        self._require_retention_ready()
                        self._require_formal_database()
                    with session_at(database) as session:
                        if expected is not None:
                            company = session.get(Company, enterprise_id)
                            if not company or normalize_match_text(company.company_name) != expected:
                                continue
                        eligible = {site_id: scope.permission for site_id, (scope, _) in scopes.items()
                                    if self.database_for(scope) == database}
                        if database == self.formal_database:
                            company = session.get(Company, enterprise_id)
                            if company is None:
                                continue
                            from sqlalchemy.exc import SQLAlchemyError
                            try:
                                expiry_by_site = {}
                                for key in eligible:
                                    try:
                                        self._check_isolated_name(scopes[key][0], company.company_name)
                                    except ValueError:
                                        continue
                                    expiry_by_site[key] = website_retention.content_ready(session.connection(), key,
                                                                                         scopes[key][1], now)
                            except SQLAlchemyError:
                                continue
                            eligible = {key:value for key,value in eligible.items() if expiry_by_site.get(key)}
                        projected = project_website_evidence(session, enterprise_id, eligible, now=now)
                        if database == self.formal_database:
                            projected = [item.model_copy(update={'transient_only': True,
                                'expires_at': min(item.expires_at,expiry_by_site[item.permission_id])}) for item in projected]
                        observations.extend(projected)
                except (ValueError, LeadError, OSError):
                    continue
            return [(fact, scopes[fact.permission_id][1]) for fact in observations
                    if fact.source_url in scopes[fact.permission_id][0].pages]
