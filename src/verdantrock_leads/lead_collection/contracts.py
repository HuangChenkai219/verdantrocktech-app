"""Small application schemas, independent of transport and legacy ORM models."""
from datetime import datetime
from decimal import Decimal
import hashlib
import json
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from pydantic import Field, field_validator, model_validator

from ..b2b_sources.models import SafeModel, Right
from ..enrichment.http import validate_url
from . import CONTRACT_VERSION

Purpose = Literal['registry_identity', 'place_discovery', 'facility_discovery', 'contact_evidence']
REQUIRED_COMPANY_FIELDS = ('name', 'address', 'company_type', 'business_contact')
Kind = Literal['registry_candidate', 'map_place', 'suspected_facility', 'confirmed_facility', 'sales_customer']


def stable_id(kind: str, *parts: str) -> str:
    return str(uuid5(NAMESPACE_URL, json.dumps([CONTRACT_VERSION, kind, *parts], separators=(',', ':'))))


def fingerprint(value: dict) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


class LeadQuery(SafeModel):
    country_code: str | None = Field(default=None, pattern=r'^[A-Z]{2}$')
    region: str | None = Field(default=None, max_length=200)
    industry: str | None = Field(default=None, max_length=120)
    provider: str | None = Field(default=None, max_length=80)
    kind: Kind | None = None
    review_status: str | None = Field(default=None, max_length=40)
    text: str | None = Field(default=None, max_length=200)
    bbox: tuple[float, float, float, float] | None = None
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=10000)

    @field_validator('bbox')
    @classmethod
    def bounds(cls, value):
        if value:
            w, s, e, n = value
            if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
                raise ValueError('invalid_bbox')
        return value


class LeadView(SafeModel):
    id: str
    revision: str = '0'
    entity_id: str | None = None
    company_id: str | None = None
    candidate_id: str | None = None
    kind: Kind
    provider: str
    source_record_id: str
    source_version: str | None = None
    country_code: str
    region: str | None = None
    fields: dict[str, str] = Field(default_factory=dict, repr=False)
    registration: dict[str, str | None] | None = None
    industries: list[str] = Field(default_factory=list)
    geometry: dict | None = None
    coordinate_kind: str | None = None
    review_status: str
    confirmations: dict[str, str]
    source_url: str | None = None
    source_license: str | None = None
    attribution: str
    permitted_destinations: list[str]
    synthetic: bool = False
    field_evidence: dict[str, dict] = Field(default_factory=dict)
    storage_scope: Literal['business','synthetic_test','isolated_business'] = 'business'
    persistence: dict = Field(default_factory=dict)


class QueryPage(SafeModel):
    schema_version: Literal['lead-collection.v1'] = CONTRACT_VERSION
    items: list[LeadView]
    total: int | None
    next_offset: int | None = None
    partial: bool = False
    network_requests: Literal[0] = 0


class CollectionScope(SafeModel):
    country_code: str = Field(pattern=r'^[A-Z]{2}$')
    region: str = Field(min_length=1, max_length=100)
    industries: list[str] = Field(min_length=1, max_length=10)
    purposes: list[Purpose] = Field(default_factory=lambda: ['registry_identity', 'place_discovery'])
    providers: list[str] | None = Field(default=None, max_length=10)

    @model_validator(mode='after')
    def unique(self):
        for values in (self.industries, self.purposes, self.providers or []):
            if len(values) != len(set(values)):
                raise ValueError('duplicate_selection')
        return self


class PlanLimits(SafeModel):
    max_requests: int = Field(default=1, ge=0, le=10)
    max_records: int = Field(default=100, ge=1, le=1000)
    max_bytes: int = Field(default=1048576, ge=1024, le=2097152)
    max_cost_usd: Decimal = Field(default=Decimal('0'), ge=0, le=1)


class SourceTask(SafeModel):
    task_id: str
    provider: str
    purposes: list[Purpose]
    mode: Literal['existing_records', 'offline_preparation']
    priority: int
    priority_rule: str
    maximum_requests: int
    maximum_records: int
    maximum_bytes: int
    estimated_cost_usd: Decimal
    blocked_reasons: list[str]
    execution_ready: bool = False
    local_read_ready: bool = False
    source_snapshot_versions: list[str] = Field(default_factory=list)
    execution_id: None = None


class PlanSnapshot(SafeModel):
    schema_version: Literal['lead-collection.v1'] = CONTRACT_VERSION
    plan_id: str
    scope_hash: str
    mode: Literal['dry_run'] = 'dry_run'
    scope: CollectionScope
    tasks: list[SourceTask]
    limits: PlanLimits
    actual_requests: Literal[0] = 0
    execution_state: None = None
    authorization_created: Literal[False] = False
    automatic_fallback: Literal[False] = False


class AcraPinnedReceiptDetail(SafeModel):
    owner_scope_sha256: str
    worker_scope_sha256: str
    prior_api_reservations: int
    execution_api_reservations: int
    execution_file_reservations: int
    execution_http_responses: int
    remaining_api: int
    remaining_file: int


class ExecutionReceipt(SafeModel):
    """New receipts never embed planning flags as if they were execution facts."""
    schema_version: Literal['lead-collection.v1'] = CONTRACT_VERSION
    execution_id: str
    task_id: str
    plan_id: str
    scope_hash: str
    authorization_id: str
    status: Literal['blocked', 'running', 'waiting', 'partial', 'completed', 'failed', 'cancelled', 'skip_unchanged']
    actual_requests: int = Field(ge=0)
    processed_records: int = Field(ge=0)
    known_total_records: int | None = Field(default=None, ge=0)
    synthetic: bool
    acra_pinned: AcraPinnedReceiptDetail | None = Field(default=None, exclude_if=lambda value: value is None)


class RelationshipPermission(SafeModel):
    """Additional reviewed derivative-use gate; cannot override source hard ceilings."""
    country_code: Literal['SG'] = 'SG'
    place_provider: Literal['osm', 'overture'] = 'osm'
    persistence: Right = 'unknown'
    review: Right = 'unknown'
    csv_export: Right = 'unknown'
    basis_url: str
    basis_reference: str = Field(min_length=10, max_length=500)
    reviewer: str = Field(min_length=1, max_length=120)
    reviewed_at: datetime
    expires_at: datetime | None = None

    @field_validator('basis_url')
    @classmethod
    def safe_url(cls, value):
        return validate_url(value)


class RelationshipEvidence(SafeModel):
    kind: Literal['shared_registration_identifier', 'independent_business_statement']
    url: str
    rights_status: Right = 'unknown'
    rights_basis: str = Field(min_length=10, max_length=500)
    uen: str = Field(pattern=r'^[0-9A-Z]{9,10}$')
    place_id: str
    country_code: Literal['SG']
    assertion: Literal['operates_place']

    @field_validator('url')
    @classmethod
    def independent_origin(cls, value):
        from urllib.parse import urlsplit
        value = validate_url(value)
        host = urlsplit(value).hostname
        if any(host == x or host.endswith('.'+x) for x in (
            'data.gov.sg', 'openstreetmap.org', 'overturemaps.org', 'google.com', 'googleapis.com', 'maps.app.goo.gl')):
            raise ValueError('independent_evidence_required')
        return value


class RelationshipCommand(SafeModel):
    relationship_id: str
    operation_id: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,100}$')
    expected_revision: str
    action: Literal['confirm', 'reject', 'defer', 'undo']
    actor: str = Field(min_length=1, max_length=120)
    reason: str = Field(min_length=1, max_length=1000)
    evidence: RelationshipEvidence | None = None

    @field_validator('actor', 'reason')
    @classmethod
    def meaningful_text(cls, value):
        if not value.strip() or any(ord(c) < 32 for c in value):
            raise ValueError('invalid_audit_text')
        return value.strip()


class RegistrationReviewCommand(SafeModel):
    candidate_id: str
    operation_id: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,100}$')
    expected_revision: str
    action: Literal['confirm', 'reject', 'defer', 'undo']
    dimension: Literal['industry', 'production', 'factory', 'sales']
    actor: str = Field(min_length=1, max_length=120)
    reason: str = Field(min_length=1, max_length=1000)
    evidence_url: str | None = None
    rights_status: Right = 'unknown'
    rights_basis: str = Field(default='', max_length=500)

    @field_validator('evidence_url')
    @classmethod
    def independent_url(cls, value):
        return RelationshipEvidence.independent_origin(value) if value else value

    @field_validator('actor', 'reason')
    @classmethod
    def audit_text(cls, value):
        return RelationshipCommand.meaningful_text(value)
