"""Formal lead admission references in the existing audited command store.

Source fields stay in their owning stores. Admission, public reads, and CRM
receive separately checked projections of current evidence.
"""
import json
from collections import Counter
from contextvars import ContextVar
from datetime import date, datetime, timezone
from typing import Literal

from pydantic import AwareDatetime, Field

from ..api.auth import ApiError
from .target_markets import matches_industry
from ..b2b_sources.acra.adapter import valid_uen
from ..b2b_sources.models import FieldFact, SafeModel
from .contracts import REQUIRED_COMPANY_FIELDS, fingerprint, stable_id
from .errors import LeadError

GRANT = 'formal_lead_destination_review'
LEAD = 'formal_lead_admission'
ADMIT = 'formal_lead_admitted'
BATCH_ADMIT = 'formal_lead_batch_admitted'
BATCH_ADMISSION_LIMIT = 100
POLICY = 'formal_lead_destination_reviewed'
PROFILE_POLICY = 'formal_lead_profile_destination_reviewed'
FOLLOWUP = 'formal_lead_followup'
FOLLOWUP_ACTION = 'formal_lead_followup_recorded'
EXPORT_BLOCKED_REASON = 'export_denied'
PUBLIC_FIELDS = frozenset({'name', 'registration_id'})
CRM_PROFILE_FIELDS = {'address': 'address', 'company_type': 'industry'}
SEARCH_SCAN_LIMIT = 1000
FollowUpStage = Literal['new','contacted','qualifying','waiting','closed']
FollowUpPriority = Literal['low','normal','high']
FollowUpOutcome = Literal['internal_review','contact_made','no_reply','meeting','qualified','closed']
FollowUpSort = Literal['newest','priority']
AddressType = Literal['registered_address', 'office_address', 'operating_place', 'production_facility']
PRIORITY_RANK = {'low':0,'normal':1,'high':2}


class FollowUpCommand(SafeModel):
    """User-entered workflow facts, without copied source fields or free-text contact data."""

    stage: FollowUpStage
    priority: FollowUpPriority
    outcome: FollowUpOutcome
    next_followup_on: date | None = None


class DestinationReview(SafeModel):
    """Minimum SG registry fields admitted under an independent Owner decision."""

    dataset_id: str = Field(pattern=r'^d_[a-f0-9]{32}$')
    review_reference: str = Field(min_length=1, max_length=200)
    expires_at: AwareDatetime
    lead_fields: list[Literal['name', 'registration_id']]
    crm_fields: list[Literal['name', 'registration_id']] = Field(default_factory=list)


class AdmissionField(SafeModel):
    """Current source-owned evidence, before an independent business destination decision."""

    field: Literal['address', 'company_type', 'business_contact']
    source_provider: str = Field(min_length=1, max_length=80)
    evidence_id: str = Field(min_length=1, max_length=120)
    permission_id: str = Field(min_length=1, max_length=120)
    fact: FieldFact
    expires_at: AwareDatetime
    address_type: AddressType | None = None
    business_location_id: str | None = Field(default=None, min_length=1, max_length=120)
    crm_source_permitted: bool = False

    @property
    def revision(self):
        return fingerprint(self.model_dump(mode='json'))

    def ready_for_review(self, now):
        if not self.fact.observed_at <= now < self.expires_at:
            return False
        if self.fact.value.strip().casefold() in {'', 'unknown', 'n/a', '未核实', '未知'}:
            return False
        if self.field == 'business_contact':
            return self.fact.public_business_contact
        return True


class ProfileDestinationReview(SafeModel):
    """One existing field evidence reference reviewed by the Owner."""

    enterprise_id: str = Field(min_length=1, max_length=100)
    evidence_id: str = Field(min_length=1, max_length=120)
    evidence_revision: str = Field(pattern=r'^[a-f0-9]{64}$')
    review_reference: str = Field(min_length=1, max_length=200)
    expires_at: AwareDatetime
    crm: bool = False
    address_type: AddressType | None = None

    def apply_address_type(self, field: AdmissionField):
        if self.address_type is None:
            return field if field.field != 'address' or field.address_type else None
        if (field.field != 'address' or field.address_type not in {None, self.address_type}
                or (field.address_type is None and not field.business_location_id)
                or (self.address_type == 'registered_address' and field.fact.evidence_kind != 'registry')):
            return None
        return field.model_copy(update={'address_type': self.address_type})


class AdmissionEvidence(SafeModel):
    enterprise_id: str
    country_code: Literal['SG']
    uen: str
    name: str = Field(min_length=1, max_length=300)
    dataset_ids: list[str] = Field(min_length=1, max_length=27)
    source_revision: str = Field(min_length=1, max_length=100)
    identity_confirmed: bool
    commercial_relevance: bool
    identity_conflict: bool
    automatic_commercial_relevance: bool = False
    synthetic: bool = False
    qualification_fields: list[AdmissionField] = Field(default_factory=list, max_length=30)
    qualification_conflict: bool = False
    address_observed_for_review: bool = False
    address_attribution_pending: bool = False


class FormalLeadService:
    def __init__(self, management, source, *, verify_owner, clock=None, synthetic=False, source_many=None,
                 admission_cohort=None, require_complete_profile=False):
        self.management = management
        self.source = source
        self.source_many = source_many
        self.admission_cohort = admission_cohort
        self.require_complete_profile = require_complete_profile
        self.verify_owner = verify_owner
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.synthetic = synthetic
        self.crm_status = None
        self.company_view = None
        self._linked_read = ContextVar('formal_linked_read', default=None)
        self._expiry = ContextVar('directory_expiry', default=None)
        self.directory = None
        self._directory_sources = None

    def _owner(self, con, principal):
        self.management._actor(con, principal, admin=True)
        owner = self.verify_owner(con)
        if not owner or owner['id'] != principal.employee_id or 'SG' not in principal.countries:
            raise ApiError('owner_session_required', 401)

    @staticmethod
    def _protect(con):
        # Install lookup indexes inside the existing authorized admission transaction.
        # Opening the desktop and reading old workspaces never migrates them.
        con.execute("CREATE INDEX IF NOT EXISTS formal_by_dataset ON objects(kind,json_extract(value,'$.review.dataset_id'))")
        con.execute("CREATE INDEX IF NOT EXISTS formal_by_evidence ON objects(kind,json_extract(value,'$.review.enterprise_id'),json_extract(value,'$.review.evidence_id'))")
        con.execute("CREATE INDEX IF NOT EXISTS formal_by_audit ON audit(target,actor,action,result)")
        con.execute("CREATE INDEX IF NOT EXISTS formal_directory_kind ON objects(kind)")
        for event in ('UPDATE', 'DELETE'):
            con.execute(f'''CREATE TRIGGER IF NOT EXISTS formal_lead_no_{event.lower()}
                BEFORE {event} ON objects WHEN OLD.kind IN ('{GRANT}','{LEAD}')
                BEGIN SELECT RAISE(ABORT,'formal lead record is immutable'); END''')

    def review_destination(self, principal, key, review: DestinationReview, *, revoke=False):
        """Trusted native host command. The HTTP installer never exposes issuance."""
        lead_fields, crm_fields = set(review.lead_fields), set(review.crm_fields)
        if ('name' not in lead_fields or not lead_fields <= PUBLIC_FIELDS or
                crm_fields and ('name' not in crm_fields or not crm_fields <= PUBLIC_FIELDS)):
            raise ApiError('destination_field_scope', 422)
        payload = dict(review=review.model_dump(mode='json'), revoked=revoke,
                       scope='singapore_registry', synthetic=self.synthetic)
        with self.management.connect() as con:
            self._owner(con, principal)

        def work(con, _):
            self._owner(con, principal)
            if not revoke and review.expires_at <= self.clock():
                raise ApiError('destination_review_expired', 409)
            self._protect(con)
            row = self.management._insert(con, GRANT, principal.employee_id, payload, key)
            return dict(id=row['id'], **payload)

        return self.management._command(principal, key, None, POLICY, None, payload, work, admin=True)

    def review_profile_destination(self, principal, key, review: ProfileDestinationReview, *, revoke=False):
        """Existing Owner authority; this command is deliberately absent from the HTTP installer."""
        payload = self._profile_review_payload(review, revoke)
        with self.management.connect() as con:
            self._owner(con, principal)

        def work(con, _):
            self._owner(con, principal)
            if not revoke:
                self._reviewable_profile_field(review)
            self._protect(con)
            row = self.management._insert(con, GRANT, principal.employee_id, payload, key)
            return dict(id=row['id'], **payload)

        return self.management._command(principal, key, None, PROFILE_POLICY, None, payload, work, admin=True)

    def _profile_review_payload(self, review, revoke):
        return dict(review=review.model_dump(mode='json'), revoked=revoke,
                    scope='singapore_company_profile', synthetic=self.synthetic)

    def _reviewable_profile_field(self, review):
        evidence = self._evidence(review.enterprise_id)
        if not evidence or not evidence.identity_confirmed or evidence.identity_conflict or evidence.qualification_conflict:
            raise ApiError('profile_evidence_unavailable', 409)
        fields = [field for field in evidence.qualification_fields if field.evidence_id == review.evidence_id]
        now = self.clock()
        if len(fields) != 1 or not fields[0].ready_for_review(now):
            raise ApiError('profile_evidence_unavailable', 409)
        if review.evidence_revision != fields[0].revision:
            raise ApiError('revision_conflict', 409)
        field = review.apply_address_type(fields[0])
        if field is None:
            raise ApiError('profile_evidence_unavailable', 409)
        if not now < review.expires_at <= field.expires_at:
            raise ApiError('destination_review_expired', 409)
        if review.crm and not self._crm_field_permitted(field):
            raise ApiError('destination_field_scope', 422)
        return evidence.name, field

    def profile_destination_confirmation(self, principal, review):
        """Return current source text to the trusted local Owner dialog."""
        with self.management.connect() as con:
            self._owner(con, principal)
            return self._reviewable_profile_field(review)

    def profile_destination_receipt(self, principal, key, review, *, revoke=False):
        payload = self._profile_review_payload(review, revoke)
        expected = fingerprint(dict(action=PROFILE_POLICY, target=None, revision=None, payload=payload))
        with self.management.connect() as con:
            self._owner(con, principal)
            command = con.execute('SELECT digest,result FROM commands WHERE actor=? AND operation_id=?',
                                  (principal.employee_id, key)).fetchone()
            if command is None:
                return None
            if command['digest'] != expected:
                raise ApiError('operation_conflict', 409)
            receipt = json.loads(command['result'])
            if (not isinstance(receipt.get('id'), str) or receipt != dict(id=receipt['id'], **payload)
                    or not con.execute("SELECT 1 FROM audit WHERE target=? AND actor=? AND action=? AND result='success'",
                                       (receipt['id'], principal.employee_id, PROFILE_POLICY)).fetchone()):
                raise ApiError('profile_review_receipt_unknown', 409)
            return receipt

    @staticmethod
    def _crm_field_permitted(field):
        limits = {'address': 1000, 'company_type': 150}
        return (field.crm_source_permitted and field.field in limits
                and len(field.fact.value) <= limits[field.field])

    def _current_grant(self, con, row, action):
        if not row or row['revision'] != 0:
            return None
        value = json.loads(row['value'])
        if value['revoked'] or value['synthetic'] != self.synthetic:
            return None
        command = con.execute('SELECT digest,result FROM commands WHERE actor=? AND operation_id=?',
                              (row['owner'], row['natural_key'])).fetchone()
        audited = con.execute("SELECT 1 FROM audit WHERE target=? AND actor=? AND action=? AND result='success'",
                              (row['id'], row['owner'], action)).fetchone()
        if (not command or not audited or json.loads(command['result']) != dict(id=row['id'], **value)
                or command['digest'] != fingerprint(dict(action=action,target=None,revision=None,payload=value))):
            return None
        return value

    def _grants(self, con, dataset_ids, purpose):
        grants = {}
        for dataset_id in sorted(set(dataset_ids)):
            row = con.execute('''SELECT * FROM objects WHERE kind=?
                AND json_extract(value,'$.review.dataset_id')=?
                ORDER BY rowid DESC LIMIT 1''', (GRANT, dataset_id)).fetchone()
            value = self._current_grant(con, row, POLICY)
            if value is None:
                return {}
            review = DestinationReview.model_validate(value['review'])
            fields = frozenset(getattr(review, purpose + '_fields'))
            if review.expires_at <= self.clock() or 'name' not in fields:
                return {}
            self._restrict_lifetime(review.expires_at)
            grants[row['id']] = fields
        return grants

    def _profile_grants(self, con, evidence, *, now):
        result = []
        for field in evidence.qualification_fields:
            if not field.ready_for_review(now):
                continue
            row = con.execute('''SELECT * FROM objects WHERE kind=?
                AND json_extract(value,'$.scope')='singapore_company_profile'
                AND json_extract(value,'$.review.enterprise_id')=? AND json_extract(value,'$.review.evidence_id')=?
                ORDER BY rowid DESC LIMIT 1''', (GRANT, evidence.enterprise_id, field.evidence_id)).fetchone()
            value = self._current_grant(con, row, PROFILE_POLICY)
            if value is None:
                continue
            review = ProfileDestinationReview.model_validate(value['review'])
            if review.expires_at > now and review.evidence_revision == field.revision:
                qualified = review.apply_address_type(field)
                if qualified is not None:
                    self._restrict_lifetime(min(review.expires_at,field.expires_at))
                    result.append((qualified, row['id'], review.crm))
        return result

    def _evidence(self, enterprise_id):
        return self._current_evidence(enterprise_id, lambda: self.source(enterprise_id))

    def _current_evidence(self, enterprise_id, read):
        try:
            value = read()
        except (ApiError, LeadError) as error:
            if error.code not in {'not_found', 'rights_denied', 'acra_candidate_unavailable'} and getattr(error, 'status', None) not in {403, 404}:
                raise
            return None
        if not value:
            return None
        evidence = AdmissionEvidence.model_validate(value)
        if evidence.enterprise_id != enterprise_id or evidence.synthetic != self.synthetic:
            return None
        if evidence.uen:
            if not valid_uen(evidence.uen) or enterprise_id != stable_id('registered_entity','SG-ACRA',evidence.uen):
                return None
        else:
            from ..cleaning import normalize_match_text
            from .sg_bca import DATASET_ID
            key = normalize_match_text(evidence.name)
            if (not key or evidence.dataset_ids != [DATASET_ID] or not evidence.qualification_fields or
                    any(v.source_provider!='sg_bca' for v in evidence.qualification_fields) or
                    enterprise_id != stable_id('named_entity','SG-BCA',key)):
                return None
        return evidence

    def _evidence_for_rows(self, rows, source_many=None):
        ids = tuple(dict.fromkeys(row['value']['enterprise_id'] for row in rows))
        many = source_many or self.source_many
        if not ids or many is None:
            return {identity: self._evidence(identity) for identity in ids}
        try:
            observed = many(ids)
        except OSError:
            # No new admission or grant is inferred. Existing business views may
            # resolve their own durable version while a source file is unavailable.
            if self.company_view is None:raise
            observed = {}
        return {identity: self._current_evidence(identity, lambda: observed.get(identity)) for identity in ids}

    @staticmethod
    def _lead_id(enterprise_id):
        return stable_id('formal_sales_lead', enterprise_id)

    @staticmethod
    def _scope(principal):
        if 'SG' not in principal.countries:
            raise ApiError('scope_forbidden',403)

    def _decision(self, con, enterprise_id, evidence, *, automatic=False, complete_profile=False, profile=None):
        selected = list(self._grants(con, evidence.dataset_ids, 'lead')) if evidence else []
        reason = ('source_not_available' if not evidence else
                  'identity_conflict' if evidence.identity_conflict else
                  'identity_unconfirmed' if not evidence.identity_confirmed else
                  'commercial_evidence_missing' if not complete_profile and not evidence.commercial_relevance else
                  'lead_destination_rights_required' if not selected else
                  'independent_business_evidence_required' if automatic and not complete_profile and not evidence.automatic_commercial_relevance
                  else None)
        result = dict(lead_id=self._lead_id(enterprise_id))
        revision = dict(enterprise_id=enterprise_id, evidence=evidence.source_revision if evidence else None,
                        grant_ids=selected)
        if complete_profile:
            if profile is None:
                profile = self._profile_grants(con, evidence, now=self.clock()) if evidence else []
            covered = {field.field for field, _, _ in profile}
            if evidence and selected and evidence.identity_confirmed and evidence.name.strip():
                covered.add('name')
            missing = [field for field in REQUIRED_COMPANY_FIELDS if field not in covered]
            if reason is None:
                if evidence.qualification_conflict:
                    reason = 'company_field_evidence_conflict'
                elif missing:
                    reason = 'required_company_fields_missing'
            result['missing_required_fields'] = missing
            revision['required_field_reviews'] = sorted(review_id for _, review_id, _ in profile)
        return dict(result, eligible=reason is None, blocked_reason=reason, revision=fingerprint(dict(revision, reason=reason)))

    def _lead_decision(self, con, row, evidence, *, profile=None):
        return self._decision(con, row['value']['enterprise_id'], evidence,
                              automatic=row['value'].get('rules_admission') is True,
                              complete_profile=row['value'].get('complete_profile_admission') is True,
                              profile=profile)

    def website_candidate_name(self, principal, enterprise_id, identity_source):
        """Only a current reviewed subject may anchor a pre-admission site."""
        with self.management.connect() as con:
            self._owner(con, principal)
            evidence = self._current_evidence(enterprise_id, lambda: identity_source(enterprise_id))
            if (not evidence or evidence.synthetic or not evidence.identity_confirmed or evidence.identity_conflict
                    or not self._grants(con, evidence.dataset_ids, 'lead')):
                return None
            return evidence.name if evidence.name.strip() else None

    def preview(self, principal, enterprise_id):
        self._scope(principal)
        evidence = self._evidence(enterprise_id)
        with self.management.connect() as con:
            row = self._find(con, self._lead_id(enterprise_id))
            return self._lead_decision(con,row,evidence) if row else self._decision(
                con,enterprise_id,evidence,complete_profile=self.require_complete_profile)

    def completion_plan(self, principal, enterprise_id, router, scope, limits):
        """Plan from current server evidence, rather than accepting client-asserted gaps."""
        with self.management.connect() as con:
            self._owner(con, principal)
            evidence = self._evidence(enterprise_id)
            if evidence is None:
                raise ApiError('source_not_available', 404)
            now = self.clock()
            profile = self._profile_grants(con, evidence, now=now)
            decision = self._decision(con, enterprise_id, evidence, complete_profile=True, profile=profile)
            missing = decision['missing_required_fields']
            review_only = []
            if 'name' in missing and evidence.identity_confirmed and evidence.name.strip():
                review_only.append('name')
            if 'address' in missing and evidence.address_observed_for_review:
                review_only.append('address')
            observed = {field.field for field in evidence.qualification_fields if field.ready_for_review(now)}
            review_only = [field for field in missing if field in review_only or field in observed]
            conflict = evidence.identity_conflict or evidence.qualification_conflict
            attribution = ['address'] if ('address' in missing and 'address' not in review_only
                                          and evidence.address_attribution_pending) else []
            current_reviews = {field.evidence_id: field for field, _, _ in profile}
            candidates = [] if conflict or not evidence.identity_confirmed else [
                dict(field=field.field, evidence_id=field.evidence_id, evidence_revision=field.revision,
                     provider=field.source_provider, expires_at=field.expires_at.isoformat(),
                     address_type=(current_reviews.get(field.evidence_id) or field).address_type,
                     approved=field.evidence_id in current_reviews, crm_allowed=self._crm_field_permitted(field))
                for field in evidence.qualification_fields if field.ready_for_review(now)]
        collect = [field for field in missing if field not in review_only and field not in attribution] if not conflict else []
        planned = router.plan_missing_company_fields(scope, collect, limits=limits)
        evidence_revision = fingerprint(dict(admission=decision['revision'], reviewed_fields=review_only,
                                             attribution_pending=attribution, conflict=conflict))
        return dict(planned, missing_required_fields=missing, destination_review_required=review_only,
                    attribution_review_required=attribution, destination_evidence=candidates,
                    evidence_conflict=conflict, evidence_revision=evidence_revision)

    def admit(self, principal, enterprise_id, key, revision, *, confirmed):
        self._scope(principal)
        if not confirmed:
            raise ApiError('confirmation_required', 422)
        with self.management.connect() as con:
            self._owner(con, principal)
        lead_id = self._lead_id(enterprise_id)
        payload = dict(enterprise_id=enterprise_id, confirmed=True)

        def work(con, _):
            self._owner(con, principal)
            evidence = self._evidence(enterprise_id)
            row = self._find(con, lead_id)
            decision = self._lead_decision(con,row,evidence) if row else self._decision(
                con,enterprise_id,evidence,complete_profile=self.require_complete_profile)
            if revision != decision['revision']:
                raise ApiError('revision_conflict', 409)
            if not decision['eligible']:
                raise ApiError(decision['blocked_reason'], 403)
            if row is None:
                row = self._insert_lead(con, principal, lead_id, enterprise_id, evidence, decision)
            return self._receipt(key, row)

        return self.management._command(principal,key,revision,ADMIT,None,payload,work,admin=True)

    def _insert_lead(self, con, principal, lead_id, enterprise_id, evidence, decision, *, automatic=False):
        value = dict(
            lead_id=lead_id, enterprise_id=enterprise_id, country_code='SG',
            source_revision=evidence.source_revision, synthetic=self.synthetic)
        if automatic:
            value['rules_admission'] = True
        if self.require_complete_profile:
            value['complete_profile_admission'] = True
            value['source_revision'] = decision['revision']
        return self.management._insert(con, LEAD, principal.employee_id, value, lead_id)

    def _batch_decision(self, con, principal):
        self._owner(con, principal)
        if self.admission_cohort is None:
            raise ApiError('formal_admission_batch_unavailable', 503)
        observations = self.admission_cohort()
        if len(observations) > BATCH_ADMISSION_LIMIT:
            raise ApiError('formal_admission_batch_limit', 409)
        revisions, selected, blocked, existing = [], [], Counter(), 0
        for enterprise_id, observed in sorted(observations.items()):
            evidence = self._current_evidence(enterprise_id, lambda: observed)
            decision = self._decision(con, enterprise_id, evidence, automatic=True,
                                      complete_profile=self.require_complete_profile)
            lead_id = decision['lead_id']
            reason = decision['blocked_reason']
            if self._find(con, lead_id) is not None:
                reason = 'already_admitted'
                existing += 1
            revisions.append((enterprise_id, decision['revision'], reason))
            if reason is None:
                selected.append((lead_id, enterprise_id, evidence, decision))
            elif reason != 'already_admitted':
                blocked[reason] += 1
        return dict(revision=fingerprint(revisions), assessed=len(revisions), existing=existing,
                    eligible=len(selected), blocked=dict(blocked)), selected

    def batch_preview(self, principal):
        with self.management.connect() as con:
            return self._batch_decision(con, principal)[0]

    def admit_batch(self, principal, key, revision, *, confirmed):
        if not confirmed:
            raise ApiError('confirmation_required', 422)
        with self.management.connect() as con:
            self._owner(con, principal)

        def work(con, _):
            report, selected = self._batch_decision(con, principal)
            if report['revision'] != revision:
                raise ApiError('revision_conflict', 409)
            if not selected:
                raise ApiError('formal_admission_batch_empty', 409)
            items = []
            for lead_id, enterprise_id, evidence, decision in selected:
                row = self._insert_lead(con, principal, lead_id, enterprise_id, evidence, decision, automatic=True)
                items.append(dict(id=lead_id, revision=row['value']['source_revision']))
            return dict(report, operation_id=key, action=BATCH_ADMIT, status='committed',
                        admitted=len(items), items=items)

        return self.management._command(principal, key, revision, BATCH_ADMIT, None, dict(confirmed=True), work,
                                        admin=True)

    def batch_operation(self, principal, key):
        with self.management.connect() as con:
            self._owner(con, principal)
            row = con.execute('SELECT result FROM commands WHERE actor=? AND operation_id=?',
                              (principal.employee_id,key)).fetchone()
            receipt = json.loads(row[0]) if row else {}
            if receipt.get('action') != BATCH_ADMIT or receipt.get('operation_id') != key:
                raise ApiError('not_found',404)
            return receipt

    def _find(self, con, lead_id):
        row = con.execute('SELECT * FROM objects WHERE kind=? AND natural_key=?', (LEAD,lead_id)).fetchone()
        if row is None:
            return None
        row = self.management._row(row)
        return row if row['value']['synthetic'] == self.synthetic else None

    @staticmethod
    def _receipt(key, row):
        return dict(id=row['value']['lead_id'], enterprise_id=row['value']['enterprise_id'],
                    operation_id=key, status='committed', revision=row['value']['source_revision'],
                    admitted_at=row['created_at'])

    def operation(self, principal, key):
        self._scope(principal)
        with self.management.connect() as con:
            self._owner(con, principal)
            row = con.execute('SELECT result FROM commands WHERE actor=? AND operation_id=?',
                              (principal.employee_id,key)).fetchone()
            receipt = json.loads(row[0]) if row else {}
            lead = self._find(con, receipt.get('id'))
            if not lead or receipt != self._receipt(key,lead):
                raise ApiError('not_found',404)
            return receipt

    def _followup_rows(self, con, lead_id, *, offset=0, limit=1):
        return [self.management._row(row) for row in con.execute('''SELECT * FROM objects WHERE kind=?
                AND json_extract(value,'$.lead_id')=? ORDER BY rowid DESC LIMIT ? OFFSET ?''',
                (FOLLOWUP,lead_id,limit,offset))]

    @staticmethod
    def _followup_current(row):
        if row is None:
            return dict(stage='new',priority='normal',next_followup_on=None)
        return {key:row['value'][key] for key in ('stage','priority','next_followup_on')}

    def _followup_decision(self, con, lead_id):
        row = self._find(con,lead_id)
        if row is None:
            raise ApiError('not_found',404)
        enterprise_id = row['value']['enterprise_id']
        decision = self._lead_decision(con,row,self._evidence(enterprise_id))
        if not decision['eligible']:
            raise ApiError(decision['blocked_reason'],403)
        rows = self._followup_rows(con,lead_id)
        latest = rows[0] if rows else None
        revision = fingerprint(dict(lead_id=lead_id,destination=decision['revision'],event=latest['id'] if latest else None))
        return latest,revision

    def followups(self, principal, lead_id, *, offset=0, limit=30):
        self._scope(principal)
        with self.management.connect() as con:
            self._owner(con,principal)
            latest,revision = self._followup_decision(con,lead_id)
            rows = self._followup_rows(con,lead_id,offset=offset,limit=limit+1)
            items = [dict(id=row['id'],recorded_at=row['created_at'],**self._followup_current(row),
                          outcome=row['value']['outcome']) for row in rows[:limit]]
        return dict(lead_id=lead_id,revision=revision,items=items,
                    next_offset=offset+limit if len(rows)>limit else None,**self._followup_current(latest))

    def follow_up(self, principal, lead_id, key, revision, command):
        self._scope(principal)
        body = FollowUpCommand.model_validate(command).model_dump(mode='json')
        payload = dict(lead_id=lead_id,**body)
        with self.management.connect() as con:
            self._owner(con,principal)

        def work(con, _):
            self._owner(con,principal)
            _,current_revision = self._followup_decision(con,lead_id)
            if revision!=current_revision:
                raise ApiError('revision_conflict',409)
            con.execute("""CREATE INDEX IF NOT EXISTS formal_followup_by_lead ON objects
                (kind,json_extract(value,'$.lead_id'))""")
            for event in ('UPDATE','DELETE'):
                con.execute(f'''CREATE TRIGGER IF NOT EXISTS formal_followup_no_{event.lower()}
                    BEFORE {event} ON objects WHEN OLD.kind='{FOLLOWUP}'
                    BEGIN SELECT RAISE(ABORT,'formal lead follow-up is immutable'); END''')
            row = self.management._insert(con,FOLLOWUP,principal.employee_id,payload,key)
            return dict(id=row['id'],lead_id=lead_id,operation_id=key,status='committed',recorded_at=row['created_at'])

        return self.management._command(principal,key,revision,FOLLOWUP_ACTION,None,payload,work,admin=True)

    def followup_operation(self, principal, key):
        self._scope(principal)
        with self.management.connect() as con:
            self._owner(con,principal)
            row = con.execute('''SELECT f.id,f.created_at,json_extract(f.value,'$.lead_id') AS lead_id,c.result
                FROM objects f JOIN commands c ON c.actor=f.owner AND c.operation_id=f.natural_key
                JOIN audit a ON a.actor=f.owner AND a.target=f.id AND a.action=? AND a.result='success'
                WHERE f.kind=? AND f.owner=? AND f.natural_key=?''',
                (FOLLOWUP_ACTION,FOLLOWUP,principal.employee_id,key)).fetchone()
            if row is not None:
                receipt = dict(id=row['id'],lead_id=row['lead_id'],operation_id=key,status='committed',recorded_at=row['created_at'])
                if json.loads(row['result'])==receipt:
                    return receipt
        raise ApiError('not_found',404)

    def projection(self, lead_id, principal, *, require_crm=True, purpose='crm'):
        """Source port consumed by CRM. None means the ID belongs to a legacy lead."""
        self._scope(principal)
        with self.management.connect() as con:
            row = self._find(con, lead_id)
            if row is None:
                return None
            enterprise_id = row['value']['enterprise_id']
            # CRM status can synchronously project this same formal lead. Reuse its
            # current observation only in that nested call, rechecking all grants.
            snapshot = self._linked_read.get()
            if snapshot and snapshot[:3] == (principal, lead_id, enterprise_id):
                evidence = self._current_evidence(enterprise_id, lambda: snapshot[3])
            else:
                evidence = self._evidence(enterprise_id)
            profile = self._profile_grants(con, evidence, now=self.clock()) if (
                evidence and row['value'].get('complete_profile_admission')) else []
            decision = self._lead_decision(con,row,evidence,profile=profile)
            selected = self._grants(con, evidence.dataset_ids, 'crm') if evidence else {}
            reason = decision['blocked_reason'] or ('crm_destination_rights_required' if not selected else None)
            if purpose != 'crm':
                reason = EXPORT_BLOCKED_REASON
            if reason:
                return dict(eligible=False,country_code='SG',prefills={},blocked_reason=reason)
            prefills = {'name': evidence.name}
            if all('registration_id' in fields for fields in selected.values()):
                prefills['registration_id'] = evidence.uen
            provenance = dict(lead_id=lead_id,enterprise_id=enterprise_id,destination_reviews=list(selected))
            for field_name, key in CRM_PROFILE_FIELDS.items():
                candidates = [(field, review_id) for field, review_id, crm in profile
                              if crm and field.field == field_name and self._crm_field_permitted(field)]
                if len(candidates) == 1:
                    field, review_id = candidates[0]
                    prefills[key] = field.fact.value.strip()
                    provenance.setdefault('profile_reviews', {})[key] = dict(
                        review_id=review_id,evidence_id=field.evidence_id,address_type=field.address_type)
            return dict(eligible=True,country_code='SG',enterprise_id=enterprise_id,
                        directory_visible=row['value'].get('complete_profile_admission') is True,
                        prefills=prefills,provenance=provenance)

    def _view(self, con, principal, row, evidence, *, decision=None, followup=None):
        lead_id = row['value']['lead_id']
        enterprise_id = row['value']['enterprise_id']
        if decision is None:
            decision = self._lead_decision(con,row,evidence)
        eligible = decision['eligible']
        crm = eligible and bool(self._grants(con,evidence.dataset_ids,'crm'))
        linked = None
        if self.crm_status and crm:
            token = self._linked_read.set((principal, lead_id, enterprise_id, evidence))
            try:
                linked = self.crm_status(principal, lead_id)
            finally:
                self._linked_read.reset(token)
        if eligible and followup is None:
            events = self._followup_rows(con,lead_id)
            followup = self._followup_current(events[0] if events else None)
        return dict(id=lead_id, enterprise_id=enterprise_id, country_code='SG',
                    admitted_at=row['created_at'], revision=decision['revision'],
                    complete_profile_admission=row['value'].get('complete_profile_admission') is True,
                    name=evidence.name if eligible else None,
                    state='converted' if linked else 'prospect' if eligible else 'needs_recheck',
                    blocked_reason=decision['blocked_reason'], crm_eligible=crm, customer_id=linked,
                    follow_up_stage=followup['stage'] if eligible else None,
                    follow_up_priority=followup['priority'] if eligible else None)

    def get(self, principal, lead_id):
        self._scope(principal)
        with self.management.connect() as con:
            row = self._find(con,lead_id)
            if not row:
                raise ApiError('not_found',404)
            evidence = self._evidence(row['value']['enterprise_id'])
            return self._profile_view(con,principal,row,evidence)

    def _profile_view(self, con, principal, row, evidence):
        # Both reads share admission, evidence expiry, destination and CRM checks.
        if not row['value'].get('complete_profile_admission'):
            return self._view(con,principal,row,evidence)
        profile = self._profile_grants(con, evidence, now=self.clock()) if evidence else []
        decision = self._lead_decision(con,row,evidence,profile=profile)
        view = self._view(con,principal,row,evidence,decision=decision)
        view['profile_fields'] = [dict(field=field.field,value=field.fact.value,address_type=field.address_type,
            source_provider=field.source_provider,source_url=field.fact.source_url,observed_at=field.fact.observed_at.isoformat(),
            evidence_id=field.evidence_id,destination_review_id=review_id)
            for field, review_id, _ in profile] if decision['eligible'] else []
        if self.company_view:
            return self.company_view(con,principal,row,evidence,view)
        return view

    def enable_directory(self, version, permitted, *, source_many=None):
        self._directory_sources = source_many
        from .daily_directory import DailyDirectory
        self.directory = DailyDirectory(version, self._directory_batch, permitted)

    def _restrict_lifetime(self, until):
        deadline = self._expiry.get()
        if deadline is not None and (not deadline or deadline[0] > until):
            deadline[:] = [until]

    def _directory_batch(self, principal, cursor, size):
        self._scope(principal)
        expiry = []
        token = self._expiry.set(expiry)
        try:
            with self.management.connect() as con:
                # A seek into the existing admission order. No OFFSET, and no repeated
                # walks of the score snapshots between batches.
                raw = con.execute('''SELECT rowid AS cursor, * FROM objects NOT INDEXED
                    WHERE rowid < ? AND kind=? AND json_extract(value,'$.synthetic')=?
                    AND json_type(value,'$.complete_profile_admission')='true'
                    ORDER BY rowid DESC LIMIT ?''',
                    (cursor if cursor is not None else 2**63-1,LEAD,int(self.synthetic),size+1)).fetchall()
                next_cursor = raw[size-1]['cursor'] if len(raw)>size else None
                views = self._profiles(con, principal, raw[:size])
            return views, next_cursor, (expiry[0]-self.clock()).total_seconds() if expiry else 900
        finally:
            self._expiry.reset(token)

    def _profiles(self, con, principal, raw):
        rows = [self.management._row(x) for x in raw]
        evidence = self._evidence_for_rows(rows,self._directory_sources)
        return [self._profile_view(con,principal,row,evidence[row['value']['enterprise_id']]) for row in rows]

    def _selected_profiles(self, principal, ids, initial):
        if initial is not None:
            by_id = {v['id']:v for v in initial}
        elif ids:
            with self.management.connect() as con:
                rows = con.execute('''SELECT * FROM objects WHERE kind=? AND natural_key IN
                      (SELECT value FROM json_each(?)) AND json_extract(value,'$.synthetic')=?
                      AND json_type(value,'$.complete_profile_admission')='true' ''',
                      (LEAD,json.dumps(ids),int(self.synthetic))).fetchall()
                by_id = {v['id']:v for v in self._profiles(con,principal,rows)}
        else:
            return []
        if any(key not in by_id or by_id[key]['state'] not in {'prospect','converted'} for key in ids):
            self.directory.invalidate()
            raise ApiError('formal_directory_changing',503)
        return [by_id[key] for key in ids]

    def _current_views(self, principal, *, complete_only, include_fields=False):
        """Use the same current evidence for dashboard counts and the daily map."""
        self._scope(principal)
        batch_size = SEARCH_SCAN_LIMIT
        with self.management.connect() as con:
            scope = "SELECT * FROM objects WHERE kind=? AND json_extract(value,'$.synthetic')=?"
            if complete_only:
                scope += " AND json_type(value,'$.complete_profile_admission')='true'"
            rows = con.execute(scope + ' ORDER BY rowid DESC LIMIT ?',
                               (LEAD, int(self.synthetic), batch_size+1)).fetchall()
            if len(rows) > batch_size:
                return None
            rows = [self.management._row(row) for row in rows]
            evidence = self._evidence_for_rows(rows)
            project = self._profile_view if include_fields else self._view
            return [project(con,principal,row,evidence[row['value']['enterprise_id']]) for row in rows]

    def business_page(self, principal, *, text='', stage=None, priority=None, sort='newest', offset=0, limit=50,
                      converted=False, industry=None, ids=None, map_search=False):
        """Daily view. Never expose historical admissions or paginate before eligibility."""
        self._scope(principal)
        if self.directory is not None:
            def select(index, initial):
                keys, count = index.select(text=text, stage=stage, priority=priority, sort=sort,
                    converted=converted, industry=industry, ids=ids, map_search=map_search, offset=offset, limit=limit)
                end = offset + limit
                summary = dict(total=count if index.complete else None, partial=not index.complete,
                    next_offset=end if end<count else None,
                    all_count=index.size if index.complete else None,
                    converted_count=index.converted if index.complete else None)
                if map_search:
                    summary['industries'] = index.industries()
                return keys, summary, initial
            (keys, summary, initial), generation = self.directory.read(principal, select)
            items = self._selected_profiles(principal,keys,initial)
            self.directory.check(principal, generation)
            return dict(summary,items=items)
        views = self._current_views(principal, complete_only=True, include_fields=True)
        if views is None:
            raise ApiError('formal_scope_incomplete', 503)
        needle = text.strip().casefold()
        matches = []
        for view in views:
            if view['state'] not in {'prospect','converted'}:
                continue
            if stage and stage != view['follow_up_stage'] or priority and priority != view['follow_up_priority']:
                continue
            if converted and view['state'] != 'converted':
                continue
            if ids is not None and view['enterprise_id' if map_search else 'id'] not in ids:
                continue
            if industry and not any(f['field']=='company_type' and matches_industry(f['value'],industry) for f in view['profile_fields']):
                continue
            if needle and needle not in view['name'].casefold() and not any(
                    needle in field['value'].casefold() for field in view['profile_fields']
                    if not map_search or field['field']=='address'):
                continue
            matches.append(view)
        if sort == 'priority':
            matches.sort(key=lambda row: PRIORITY_RANK[row['follow_up_priority']], reverse=True)
        end = offset + limit
        active = [v for v in views if v['state'] in {'prospect','converted'}]
        result = dict(items=matches[offset:end], total=len(matches), partial=False,
                      all_count=len(active), converted_count=sum(v['state']=='converted' for v in active),
                      next_offset=end if end < len(matches) else None)
        if map_search:
            result['industries'] = sorted({f['value'] for v in active for f in v['profile_fields']
                                           if f['field']=='company_type'})
        return result

    def current_map_enterprises(self, principal, candidates=None):
        self._scope(principal)
        if self.directory is not None and candidates is not None:
            (keys, initial), generation = self.directory.read(principal,
                lambda index, initial: (index.ids_for_enterprises(candidates), initial))
            items = self._selected_profiles(principal,keys,initial)
            self.directory.check(principal, generation)
            return frozenset(v['enterprise_id'] for v in items)
        views = self._current_views(principal, complete_only=True)
        if views is None:
            raise ApiError('formal_map_scope_incomplete', 503)
        return frozenset(v['enterprise_id'] for v in views if v['state'] in {'prospect','converted'})

    def workbench_counts(self, principal, *, complete_only=False):
        self._scope(principal)
        if complete_only and self.directory is not None:
            metrics, generation = self.directory.read(principal,lambda index, _: dict(
                formal_leads=index.size if index.complete else None,
                converted_leads=index.converted if index.complete and self.crm_status else None,
                formal_counts_partial=not index.complete, directory_building=not index.complete))
            self.directory.check(principal,generation)
            return metrics
        views = self._current_views(principal, complete_only=complete_only)
        if views is None:
            return dict(formal_leads=None,converted_leads=None,formal_counts_partial=True)
        states = [v['state'] for v in views]
        return dict(formal_leads=sum(state in {'prospect','converted'} for state in states),
                    converted_leads=states.count('converted') if self.crm_status else None,
                    formal_counts_partial=False)

    def list(self, principal, *, text='', stage=None, priority=None, sort='newest', offset=0, limit=50):
        self._scope(principal)
        scope = " FROM objects WHERE kind=? AND json_extract(value,'$.synthetic')=?"
        args = (LEAD, int(self.synthetic))
        with self.management.connect() as con:
            if not text and stage is None and priority is None and sort=='newest':
                total, = con.execute('SELECT count(*)' + scope, args).fetchone()
                rows = [self.management._row(row) for row in con.execute(
                    'SELECT *' + scope + ' ORDER BY rowid DESC LIMIT ? OFFSET ?', (*args, limit, offset))]
                evidence = self._evidence_for_rows(rows)
                items = [self._view(con,principal,row,evidence[row['value']['enterprise_id']]) for row in rows]
                return dict(items=items,total=total,next_offset=offset+limit if offset+limit<total else None,partial=False)

            rows = con.execute('SELECT *' + scope + ' ORDER BY rowid DESC LIMIT ?',
                               (*args, SEARCH_SCAN_LIMIT+1)).fetchall()
            partial = len(rows) > SEARCH_SCAN_LIMIT
            rows = [self.management._row(row) for row in rows[:SEARCH_SCAN_LIMIT]]
            evidence = self._evidence_for_rows(rows)
            needle = text.casefold()
            matches = []
            for row in rows:
                identity = row['value']['enterprise_id']
                source = evidence[identity]
                if text and (not source or needle not in source.name.casefold()):
                    continue
                decision = self._lead_decision(con,row,source)
                if not decision['eligible']:
                    if not (text or stage or priority):
                        matches.append((row,source,decision,None))
                    continue
                events = self._followup_rows(con,row['value']['lead_id'])
                followup = self._followup_current(events[0] if events else None)
                if (stage is None or followup['stage']==stage) and (priority is None or followup['priority']==priority):
                    matches.append((row,source,decision,followup))
            if sort=='priority':
                matches.sort(key=lambda item:PRIORITY_RANK[item[3]['priority']] if item[3] else -1,reverse=True)
            end = offset + limit
            items = [self._view(con,principal,row,source,decision=decision,followup=followup)
                     for row,source,decision,followup in matches[offset:end]]
        return dict(items=items,total=None if partial else len(matches),next_offset=end if end<len(matches) else None,
                    partial=partial)
