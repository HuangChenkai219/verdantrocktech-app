"""Project live, reviewed website fields without fetching or copying content."""

from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
import re
from typing import Literal
from urllib.parse import urlsplit

from pydantic import ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..b2b_sources.models import RightsGrant, SafeModel
from ..models import Company
from .contacts import valid_email
from .evidence import EvidenceManager
from .http import validate_url
from .models import CompanyFact, FieldEvidence, Proposal, WebsitePermission


WEBSITE_COLLECTION_FIELDS = frozenset({
    'website', 'company_name', 'industry_category', 'products', 'business_role', 'factory_evidence', 'phone', 'email',
})
WEBSITE_PROJECTION_FIELDS = WEBSITE_COLLECTION_FIELDS | {'address'}


def _check_review_pages(pages):
    if len(set(pages)) != len(pages):
        raise ValueError('website_scope_duplicate_page')
    host = urlsplit(validate_url(pages[0])).hostname
    for page in pages:
        url = urlsplit(validate_url(page))
        if (url.geturl() != page or url.hostname != host or url.path == '/robots.txt'
                or '%' in url.path or '//' in url.path or any(part in {'.', '..'} for part in url.path.split('/'))):
            raise ValueError('website_scope_unsafe_page')


class WebsiteAdmissionProposal(SafeModel):
    """Discovered site and independently checked rights facts, with no send authority."""

    enterprise_id: str
    pages: tuple[str, ...] = Field(min_length=1, max_length=6, repr=False)
    identity_evidence_url: str = Field(max_length=920, repr=False)
    public_company_name: str | None = Field(default=None, min_length=2, max_length=300, repr=False)
    registry_candidate: Literal[True] | None = None
    terms_url: str = Field(max_length=1000, repr=False)
    rights_summary: str = Field(min_length=8, max_length=440, repr=False)
    fields: tuple[str, ...] = Field(min_length=1, max_length=len(WEBSITE_COLLECTION_FIELDS))
    retain_days: int = Field(ge=1, le=90)
    expires_at: datetime

    @model_validator(mode='after')
    def _bounded(self):
        _check_review_pages(self.pages)
        evidence = urlsplit(validate_url(self.identity_evidence_url))
        if self.registry_candidate:
            from ..lead_collection.contracts import RelationshipEvidence

            RelationshipEvidence.independent_origin(self.identity_evidence_url)
        if (self.registry_candidate and not self.public_company_name
                or evidence.geturl() != self.identity_evidence_url
                or evidence.hostname.removeprefix('www.') == urlsplit(self.pages[0]).hostname.removeprefix('www.')
                or validate_url(self.terms_url) != self.terms_url
                or not self.rights_summary.isprintable() or self.rights_summary != self.rights_summary.strip()
                or (self.public_company_name is not None and
                    (not self.public_company_name.isprintable()
                     or self.public_company_name != self.public_company_name.strip()))
                or not set(self.fields) <= WEBSITE_COLLECTION_FIELDS or len(set(self.fields)) != len(self.fields)):
            raise ValueError('website_projection_scope')
        return self

    @property
    def review_basis(self):
        from ..lead_collection.contracts import fingerprint
        if self.registry_candidate:
            prefix = 'third_party_registry_candidate_website:'
        else:
            prefix = 'third_party_formal_website:' if self.public_company_name else 'third_party_official_website:'
        return prefix + fingerprint(self.model_dump(mode='json', exclude_none=True))


class WebsiteProjectionPermission(SafeModel):
    """Server-owned grant for an exact WebsitePermission, without collection authority."""

    grant: RightsGrant
    retention_days: int = Field(ge=1, le=365)


class WebsiteCollectionScope(SafeModel):
    """Immutable input for an already authorized SG Worker website operation."""

    model_config = ConfigDict(frozen=True)

    enterprise_id: str
    permission: WebsiteProjectionPermission
    pages: tuple[str, ...] = Field(min_length=1, max_length=6)

    @model_validator(mode='after')
    def _bounded(self):
        _check_review_pages(self.pages)
        if set(self.permission.grant.fields) - WEBSITE_PROJECTION_FIELDS:
            raise ValueError('website_scope_unsupported_field')
        return self

    @property
    def collection_allowed(self):
        return set(self.permission.grant.fields) <= WEBSITE_COLLECTION_FIELDS

    @property
    def request_urls(self):
        if not self.collection_allowed:
            raise ValueError('website_collection_rights_required')
        return (f'https://{urlsplit(self.pages[0]).hostname}/robots.txt', *self.pages)

    def check(self, company, site, now):
        grant = self.permission.grant
        if (company.internal_id != self.enterprise_id or company.country_code != 'SG'
                or not site or site.website_url != self.pages[0] or not _current_permission(grant, company, site, now)):
            raise ValueError('website_collection_scope_denied')


class WebsiteFieldObservation(SafeModel):
    evidence_id: str
    field_name: str
    field_value: str = Field(repr=False)
    source_url: str = Field(repr=False)
    observed_at: datetime
    verification_status: Literal['approved'] = 'approved'
    business_location_id: str | None
    permission_id: str
    expires_at: datetime
    transient_only: bool = False


def _utc(value: datetime) -> datetime:
    # SQLite SQLAlchemy round trips UTC without retaining the tzinfo.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _current_permission(grant, company, site, now):
    return (grant.provider_id == 'official_website' and grant.product_id == 'company_public_profile'
            and grant.dataset_id == site.id and site.company_id == company.internal_id
            and grant.contract_reference == site.rights_basis and grant.license_url == site.terms_url
            and company.country_code in grant.countries and 'legal_entity' in grant.identity_kinds
            and not grant.restricted_for_marketing and grant.expires_at is not None
            and grant.reviewed_at <= now < grant.expires_at
            and grant.commercial_internal == grant.b2b_prospecting == grant.retention == 'permitted'
            and site.identity_status == 'human_confirmed' and site.actor
            and site.access_status == site.storage_status == 'permitted')


def _current_expiry(permission, company, site, evidence, now):
    grant = permission.grant
    if (not _current_permission(grant, company, site, now) or evidence.field_name not in grant.fields
            or evidence.rights_basis != site.rights_basis
            or evidence.verified_at is None or not evidence.reviewer):
        return None
    observed = _utc(evidence.observed_at)
    if not observed <= _utc(evidence.verified_at) <= now:
        return None
    expires = min(_utc(grant.expires_at), observed + timedelta(days=permission.retention_days))
    return expires if expires > now else None


def _business_value(evidence, company, site):
    host = urlsplit(validate_url(site.website_url)).hostname
    source = urlsplit(validate_url(evidence.source_url)).hostname
    if not host or not source or host.removeprefix('www.') != source.removeprefix('www.'):
        return False
    if evidence.field_name == 'website':
        value_host = urlsplit(validate_url(evidence.field_value)).hostname
        return bool(value_host and value_host.removeprefix('www.') == host.removeprefix('www.'))
    if evidence.field_name == 'email':
        return valid_email(evidence.field_value, host)
    if evidence.field_name == 'phone':
        # Current pilot display permits reviewed Singapore fixed lines only.
        return company.country_code == 'SG' and bool(re.fullmatch(r'\+656[0-9]{7}', evidence.field_value))
    return True


def project_website_evidence(
    session: Session,
    company_id: str,
    permissions: Mapping[str, WebsiteProjectionPermission],
    *,
    now: datetime | None = None,
) -> list[WebsiteFieldObservation]:
    """Read reviewed current facts only, with finite rights and no raw-Company fallback."""
    if not permissions or not (company := session.get(Company, company_id)):
        return []
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError('timezone_required')
    rows = session.execute(select(CompanyFact, FieldEvidence, WebsitePermission)
        .join(FieldEvidence, FieldEvidence.evidence_id == CompanyFact.evidence_id)
        .join(WebsitePermission, WebsitePermission.id == FieldEvidence.permission_id)
        .where(CompanyFact.company_id == company_id, FieldEvidence.company_id == company_id,
               FieldEvidence.source_provider == 'official_website', FieldEvidence.verification_status == 'approved',
               CompanyFact.field_name == FieldEvidence.field_name, CompanyFact.field_value == FieldEvidence.field_value)
        .order_by(FieldEvidence.field_name, FieldEvidence.evidence_id)).all()
    manager = EvidenceManager(session)
    results = []
    for fact, evidence, site in rows:
        permission = permissions.get(site.id)
        if not permission or fact.scope != (evidence.business_location_id or 'company'):
            continue
        expires_at = _current_expiry(permission, company, site, evidence, now)
        if not expires_at:
            continue
        try:
            proposal = Proposal(**{key: getattr(evidence, key) for key in Proposal.model_fields})
            manager._validate(proposal)
            if (not _business_value(evidence, company, site)
                    or evidence.field_name == 'address' and manager._value(evidence) != evidence.field_value):
                continue
        except ValueError:
            continue
        results.append(WebsiteFieldObservation(evidence_id=evidence.evidence_id, field_name=evidence.field_name,
            field_value=evidence.field_value, source_url=evidence.source_url, observed_at=_utc(evidence.observed_at),
            business_location_id=evidence.business_location_id, permission_id=site.id, expires_at=expires_at))
    return results
