from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from verdantrock_leads.api.auth import ApiError, Principal
from verdantrock_leads.b2b_sources.models import RightsGrant
from verdantrock_leads.enrichment.evidence import EvidenceManager
from verdantrock_leads.enrichment.fusion import WebsiteCollectionScope, WebsiteProjectionPermission, project_website_evidence
from verdantrock_leads.enrichment.fusion_authority import REVIEW, RIGHTS, WebsiteEvidenceAccess
from verdantrock_leads.enrichment.models import CompanyFact, FieldEvidence, Proposal, WebsitePermission
from verdantrock_leads.lead_collection.contracts import stable_id
from verdantrock_leads.lead_collection.formal_leads import DestinationReview, FormalLeadService, ProfileDestinationReview
from verdantrock_leads.management.contracts import EmployeeWrite
from verdantrock_leads.management.service import ManagementService
from verdantrock_leads.models import Base, BusinessLocation, Company


@pytest.fixture
def reviewed_site(tmp_path, monkeypatch):
    now = datetime.now(timezone.utc)
    monkeypatch.setattr('verdantrock_leads.enrichment.evidence.utcnow', lambda: now)
    engine = create_engine(f'sqlite:///{tmp_path / "synthetic.sqlite3"}')
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        company = Company(internal_id=stable_id('registered_entity','SG-ACRA','202600001A'),
                          company_name='Synthetic Company Pte Ltd', normalized_name='synthetic company',
                          country_code='SG', phone='+6581241234', website='https://directory.test/')
        session.add(company)
        session.flush()
        site = WebsitePermission(company_id=company.internal_id, website_url='https://synthetic.test/',
            discovery_provider='manual', identity_status='human_confirmed', access_status='permitted',
            storage_status='permitted', rights_basis='scoped-owner-terms-v1', terms_url='https://synthetic.test/terms', actor='reviewer')
        session.add(site)
        session.flush()
        grant = RightsGrant(provider_id='official_website', product_id='company_public_profile', dataset_id=site.id,
            contract_reference=site.rights_basis, license_url=site.terms_url, countries=['SG'],
            identity_kinds=['legal_entity'], fields=['business_role', 'email', 'phone'], commercial_internal='permitted',
            b2b_prospecting='permitted', retention='permitted', reviewer='owner',
            reviewed_at=now-timedelta(days=1), expires_at=now+timedelta(days=20))

        def propose(field_name, field_value, *, approve=True, age=5, location_id=None):
            manager = EvidenceManager(session)
            evidence = manager.propose(Proposal(company_id=company.internal_id, business_location_id=location_id,
                field_name=field_name, field_value=field_value,
                source_provider='official_website', source_url='https://synthetic.test/contact', permission_id=site.id,
                observed_at=now-timedelta(days=age), license_status='permitted', rights_basis=site.rights_basis, confidence=0.95))
            if approve:
                manager.decide(evidence.evidence_id, 'accept', 'reviewer', 'Checked source and field')
            return evidence

        yield session, company, site, grant, propose, now
    engine.dispose()


def test_projection_uses_reviewed_current_claims_and_no_raw_company_fallback(reviewed_site):
    session, company, site, grant, propose, now = reviewed_site
    role = propose('business_role', 'manufacturer')
    propose('email', 'sales@synthetic.test', approve=False)
    assert not project_website_evidence(session, company.internal_id, {}, now=now)
    projected = project_website_evidence(session, company.internal_id,
        {site.id: WebsiteProjectionPermission(grant=grant, retention_days=30)}, now=now)
    assert [(item.evidence_id, item.field_name, item.field_value) for item in projected] == [
        (role.evidence_id, 'business_role', 'manufacturer')]
    assert projected[0].expires_at == grant.expires_at


def test_revocation_and_short_field_retention_hide_previous_claims(reviewed_site):
    session, company, site, grant, propose, now = reviewed_site
    propose('business_role', 'manufacturer')
    assert not project_website_evidence(session, company.internal_id,
        {site.id: WebsiteProjectionPermission(grant=grant, retention_days=1)}, now=now)
    permission = WebsiteProjectionPermission(grant=grant, retention_days=30)
    assert project_website_evidence(session, company.internal_id, {site.id: permission}, now=now)
    site.storage_status = 'denied'
    session.flush()
    assert not project_website_evidence(session, company.internal_id, {site.id: permission}, now=now)


@pytest.mark.parametrize('changes', [
    {'dataset_id': 'another-website'}, {'provider_id': 'sg_acra'}, {'expires_at': None},
    {'identity_kinds': ['place']}, {'contract_reference': 'another-rights-reference'},
    {'fields': ['email']}, {'retention': 'unknown'}, {'restricted_for_marketing': True},
])
def test_wrong_source_or_scope_is_ineligible(reviewed_site, changes):
    session, company, site, grant, propose, now = reviewed_site
    propose('business_role', 'manufacturer')
    assert not project_website_evidence(session, company.internal_id,
        {site.id: WebsiteProjectionPermission(grant=grant.model_copy(update=changes), retention_days=30)}, now=now)


def test_reviewed_website_projection_excludes_mobile_and_offdomain_addresses(reviewed_site):
    session, company, site, grant, propose, now = reviewed_site
    propose('phone', company.phone)
    propose('email', 'sales@unrelated.test')
    permission = WebsiteProjectionPermission(grant=grant, retention_days=30)
    assert not project_website_evidence(session, company.internal_id, {site.id: permission}, now=now)


def test_scoped_worker_only_visits_exact_pages_and_keeps_permitted_fields_pending(reviewed_site):
    from verdantrock_leads.enrichment.config import EnrichmentConfig
    from verdantrock_leads.enrichment.service import EnrichmentService

    session, company, site, grant, _, _ = reviewed_site
    permission = WebsiteProjectionPermission(grant=grant.model_copy(update={'fields': ['website']}), retention_days=15)
    scope = WebsiteCollectionScope(enterprise_id=company.internal_id, permission=permission,
        pages=(site.website_url, 'https://synthetic.test/about'))
    service = EnrichmentService(session, EnrichmentConfig(min_interval_seconds=0, auto_apply=True),
        owner_website_source=site.rights_basis)
    calls = []

    def wire(url):
        calls.append(url)
        if url.endswith('robots.txt'):
            return 200, 'text/plain', b'User-agent: *\nAllow: /'
        return 200, 'text/html', b'''<title>Synthetic Company Pte Ltd</title>
            <meta name="description" content="Unlicensed company description">
            <a href="/contact">Contact</a><a href="mailto:sales@synthetic.test">Sales</a>
            <p>We manufacture ready mix concrete. See our factory.</p>'''

    report = service.run(company.internal_id, website_id=site.id, execution_id=str(uuid4()),
        wire=wire, collection_scope=scope)
    assert calls == list(scope.request_urls)
    assert report['status'] == 'extracted_pending_review' and report['email_count'] == 0
    assert 'Unlicensed company description' not in str(report) and 'business' not in report
    [evidence] = session.scalars(select(FieldEvidence)).all()
    assert evidence.field_name == 'website' and evidence.verification_status != 'approved'
    assert not session.scalars(select(CompanyFact)).all()

    site.storage_status = 'denied'
    calls.clear()
    with pytest.raises(ValueError, match='website_collection_scope_denied'):
        service.run(company.internal_id, website_id=site.id, execution_id=str(uuid4()),
            wire=wire, collection_scope=scope)
    assert not calls

    site.storage_status = 'permitted'
    scope.permission.grant.fields.append('city')
    with pytest.raises(ValueError, match='website_scope_unsupported_field'):
        service.run(company.internal_id, website_id=site.id, execution_id=str(uuid4()),
            wire=wire, collection_scope=scope)
    assert not calls


def test_scoped_contacts_only_retain_corroborated_company_values(reviewed_site):
    from verdantrock_leads.enrichment.config import EnrichmentConfig
    from verdantrock_leads.enrichment.service import EnrichmentService

    session, company, site, grant, _, _ = reviewed_site
    permission = WebsiteProjectionPermission(grant=grant.model_copy(update={'fields': ['email', 'phone']}), retention_days=15)
    scope = WebsiteCollectionScope(enterprise_id=company.internal_id, permission=permission, pages=(site.website_url,))
    service = EnrichmentService(session, EnrichmentConfig(min_interval_seconds=0), owner_website_source=site.rights_basis)
    body = b'''<html><title>Synthetic Company Pte Ltd</title>
      <a href="tel:+6561119999">Undesignated phone</a>
      <script type="application/ld+json">[
        {"@type":"Organization","legalName":"Synthetic Company Pte Ltd","address":{"addressCountry":"SG"},
         "telephone":"+6561112345","email":"sales@synthetic.test",
         "contactPoint":[{"contactType":"sales","telephone":"+6581113456","email":"private@synthetic.test"},
                         {"contactType":"sales","email":"sales@unrelated.test"}],
         "publisher":{"@type":"Organization","name":"Publishing partner","telephone":"+6562224000",
                      "email":"contact@synthetic.test"}},
        {"@type":"Organization","name":"Unrelated Company","address":{"addressCountry":"SG"},
         "telephone":"+6563334567","email":"office@synthetic.test"}
      ]</script></html>'''

    def wire(url):
        return (200, 'text/plain', b'User-agent: *\nAllow: /') if url.endswith('robots.txt') else (200, 'text/html', body)

    report = service.run(company.internal_id, website_id=site.id, execution_id=str(uuid4()), wire=wire, collection_scope=scope)
    assert report['email_count'] == report['phone_count'] == 1
    facts = {(row.field_name, row.field_value) for row in session.scalars(select(FieldEvidence))}
    assert facts == {('email', 'sales@synthetic.test'), ('phone', '+6561112345')}
    assert not session.scalars(select(CompanyFact)).all()
    assert '+6561112345' not in str(report) and 'sales@synthetic.test' not in str(report)


@pytest.mark.parametrize('page', ['https://other.test/', 'https://synthetic.test/a/../about',
    'https://synthetic.test/a/%2e%2e/about', 'https://synthetic.test/robots.txt', 'https://synthetic.test/'])
def test_scoped_review_rejects_noncanonical_or_unauthorized_page_paths(reviewed_site, page):
    _, company, site, grant, _, _ = reviewed_site
    permission = WebsiteProjectionPermission(grant=grant.model_copy(update={'fields': ['website']}), retention_days=15)
    with pytest.raises(ValueError, match='website_scope_'):
        WebsiteCollectionScope(enterprise_id=company.internal_id, permission=permission, pages=(site.website_url, page))


@pytest.fixture
def projection_review(reviewed_site, tmp_path):
    session, company, site, grant, propose, now = reviewed_site
    propose('business_role', 'manufacturer')
    session.commit()
    management = ManagementService.create(tmp_path / 'management.sqlite3', isolated_root=tmp_path)
    owner = management.bootstrap_employee(EmployeeWrite(issuer='https://owner.fixture.invalid', subject='test-owner',
        display_name='Isolated Owner', role='admin', countries=['SG']))
    principal = Principal(employee_id=owner['id'], role='admin', countries=['SG'])
    clock = [now]
    access = WebsiteEvidenceAccess(management, tmp_path / 'synthetic.sqlite3',
        verify_owner=lambda _: owner, clock=lambda: clock[0])
    scope = WebsiteCollectionScope(enterprise_id=company.internal_id,
        permission=WebsiteProjectionPermission(grant=grant.model_copy(update={
            'reviewer': owner['id'], 'fields': ['business_role']}), retention_days=30),
        pages=(site.website_url, 'https://synthetic.test/contact'))
    return management, access, principal, scope, clock


def test_fusion_website_authority_projects_only_current_audited_scope(projection_review):
    management, access, principal, scope, clock = projection_review
    assert access.project(scope.enterprise_id) == []
    key = str(uuid4())
    approved = access.review_projection(principal, key, scope)
    assert access.review_projection(principal, key, scope) == approved
    [fact] = access.project(scope.enterprise_id)
    assert (fact.field_name, fact.field_value, fact.permission_id) == (
        'business_role', 'manufacturer', scope.permission.grant.dataset_id)
    assert access.project(str(uuid4())) == []
    assert WebsiteEvidenceAccess(management, access.database, verify_owner=lambda _: None).project(scope.enterprise_id) == []

    expired = scope.model_copy(update={'permission': scope.permission.model_copy(update={
        'grant': scope.permission.grant.model_copy(update={'expires_at': clock[0] + timedelta(seconds=1)})})})
    access.review_projection(principal, str(uuid4()), expired)
    clock[0] += timedelta(seconds=2)
    assert access.project(scope.enterprise_id) == []
    access.review_projection(principal, str(uuid4()), scope)
    assert access.project(scope.enterprise_id)
    access.review_projection(principal, str(uuid4()), scope, revoke=True)
    assert access.project(scope.enterprise_id) == []


def test_admission_fields_require_matching_subject_and_current_website_review(projection_review, reviewed_site):
    _, access, principal, scope, _ = projection_review
    session, company, _, _, propose, _ = reviewed_site
    email = propose('email', 'sales@synthetic.test')
    session.commit()
    expanded = scope.model_copy(update={'permission': scope.permission.model_copy(update={
        'grant': scope.permission.grant.model_copy(update={'fields': ['business_role', 'email']})})})
    review = access.review_projection(principal, str(uuid4()), expanded)

    business, contact = access.admission_fields(scope.enterprise_id, company.company_name)
    assert business.field == 'company_type' and business.fact.source_field == 'business_role'
    assert contact.field == 'business_contact' and contact.fact.public_business_contact
    assert contact.evidence_id == email.evidence_id and contact.permission_id == review['id']
    assert not contact.crm_source_permitted and not business.crm_source_permitted
    assert access.admission_fields(scope.enterprise_id, 'Other Company Pte Ltd') == []

    access.review_projection(principal, str(uuid4()), expanded, revoke=True)
    assert access.admission_fields(scope.enterprise_id, company.company_name) == []


def test_reviewed_office_address_closes_profile_without_acquisition_or_crm_copy(projection_review, reviewed_site):
    from verdantrock_leads.enrichment.service import EnrichmentService
    from verdantrock_leads.worker.service import WorkerService

    management, access, principal, scope, clock = projection_review
    session, company, site, _, propose, _ = reviewed_site
    location = BusinessLocation(company_id=company.internal_id, latitude=1.35, longitude=103.8)
    session.add(location)
    session.flush()
    address = propose('address', '1 Fictional Way, Singapore 000001', location_id=location.id)
    propose('email', 'sales@synthetic.test')
    session.commit()
    entity, name = company.internal_id, company.company_name
    access.review_projection(principal, str(uuid4()), scope)
    assert {field.field for field in access.admission_fields(entity, name)} == {'company_type'}

    address_scope = scope.model_copy(update={'permission': scope.permission.model_copy(update={
        'grant': scope.permission.grant.model_copy(update={'fields': ['business_role', 'email', 'address']})})})
    access.review_projection(principal, str(uuid4()), address_scope)
    worker = WorkerService.create(management.path.parent / 'worker.sqlite3')
    with pytest.raises(ApiError, match='website_collection_rights_required'):
        access.review_collection(principal, str(uuid4()), address_scope, worker=worker)
    calls = []
    with pytest.raises(ValueError, match='website_collection_rights_required'):
        EnrichmentService(session, owner_website_source=site.rights_basis).run(entity, website_id=site.id, execution_id=str(uuid4()),
            wire=calls.append, collection_scope=address_scope)
    assert not calls
    assert all(item.field_name != 'address' for item in access.project(entity))

    dataset = 'd_c0650f23e94c42e7a20921f4c5b75c24'

    def source(enterprise_id):
        assert enterprise_id == entity
        return dict(enterprise_id=entity, country_code='SG', uen='202600001A', name=name, dataset_ids=[dataset],
                    source_revision='fixture-registry', identity_confirmed=True, identity_conflict=False,
                    commercial_relevance=False, synthetic=True, qualification_fields=access.admission_fields(entity, name))

    formal = FormalLeadService(management, source, verify_owner=access.verify_owner, clock=lambda: clock[0],
                               synthetic=True, require_complete_profile=True)
    formal.review_destination(principal, str(uuid4()), DestinationReview(dataset_id=dataset,
        review_reference='Fixture registry rights', expires_at=clock[0]+timedelta(days=2), lead_fields=['name'],
        crm_fields=['name']))
    for field in access.admission_fields(entity, name):
        review = ProfileDestinationReview(enterprise_id=entity, evidence_id=field.evidence_id,
            evidence_revision=field.revision, review_reference='Fixture destination and published address label',
            expires_at=clock[0]+timedelta(days=1))
        if field.field == 'address':
            assert field.business_location_id == location.id and field.address_type is None
            with pytest.raises(ApiError, match='profile_evidence_unavailable'):
                formal.review_profile_destination(principal, str(uuid4()), review)
            with pytest.raises(ApiError, match='profile_evidence_unavailable'):
                formal.review_profile_destination(principal, str(uuid4()),
                    review.model_copy(update={'address_type': 'registered_address'}))
            review = review.model_copy(update={'address_type': 'office_address'})
            with pytest.raises(ApiError, match='destination_field_scope'):
                formal.review_profile_destination(principal, str(uuid4()), review.model_copy(update={'crm': True}))
        formal.review_profile_destination(principal, str(uuid4()), review)
    preview = formal.preview(principal, entity)
    assert preview['eligible']
    admitted = formal.admit(principal, entity, str(uuid4()), preview['revision'], confirmed=True)
    profile = formal.get(principal, admitted['id'])['profile_fields']
    [address_view] = [field for field in profile if field['field'] == 'address']
    assert address_view['address_type'] == 'office_address'
    assert address_view['evidence_id'] == address.evidence_id
    assert formal.projection(admitted['id'], principal)['prefills'] == {'name': name}

    location.address = '25 Different Street'
    session.commit()
    assert formal.preview(principal, entity)['missing_required_fields'] == ['address']
    assert formal.get(principal, admitted['id'])['profile_fields'] == []


def test_reviewed_admission_is_audited_and_does_not_create_execution_authority(projection_review):
    from verdantrock_leads.enrichment.fusion import WebsiteAdmissionProposal
    from verdantrock_leads.lead_collection.bridges import session_at
    from verdantrock_leads.models import BusinessLocation, SourceRecord
    from verdantrock_leads.worker.service import WorkerService

    management, access, principal, scope, clock = projection_review
    proposal = WebsiteAdmissionProposal(enterprise_id=scope.enterprise_id, pages=('https://first-party.test/',),
        identity_evidence_url='https://registry.test/company', terms_url='https://first-party.test/terms',
        rights_summary='Explicit first-party permission for local business profile review.',
        fields=('website', 'email'), retain_days=15, expires_at=clock[0] + timedelta(days=20))
    worker = WorkerService.create(management.path.parent / 'worker.sqlite3')
    with pytest.raises(ApiError, match='website_projection_scope'):
        access.admission_subject(principal, proposal)
    with session_at(access.database, write=True) as session:
        location = BusinessLocation(company_id=scope.enterprise_id, latitude=1.3, longitude=103.8)
        session.add(location)
        session.flush()
        session.add(SourceRecord(company_id=scope.enterprise_id, location_id=location.id, source_provider='overture',
            source_record_id='fixture', source_version='fixture', source_license='CDLA-Permissive-2.0', dedupe_reason='fixture'))
    assert access.admission_subject(principal, proposal) == 'Synthetic Company Pte Ltd'
    assert access.collection_cohort(principal, worker=worker) == ()
    operation = str(uuid4())
    decision = access.admit_reviewed_site(principal, operation, proposal, worker=worker)
    assert access.admit_reviewed_site(principal, operation, proposal, worker=worker) == decision
    with pytest.raises(ApiError, match='website_projection_scope'):
        access.admit_reviewed_site(principal, operation, proposal.model_copy(update={'retain_days': 16}), worker=worker)
    approved, _ = access.collection_preview(principal, scope.enterprise_id, worker=worker)
    assert approved.pages == proposal.pages
    assert approved.permission.grant.crm_storage == approved.permission.grant.csv_export == 'denied'
    assert access.collection_receipt(principal, scope.enterprise_id, operation, worker=worker) is None
    with worker.store.connect() as con:
        assert con.execute('SELECT count(*) FROM provider_usage').fetchone()[0] == 0
    with management.connect() as con:
        assert con.execute('SELECT count(*) FROM objects WHERE kind=?', (RIGHTS,)).fetchone()[0] == 1


@pytest.mark.parametrize('retention_end,registry_candidate', [
    ('expired',False), ('revoked',False), ('scope_replaced',False), ('revoked',True),
])
def test_formal_website_admission_writes_only_isolated_evidence_and_rechecks_identity(
        projection_review, monkeypatch, retention_end, registry_candidate):
    import sqlite3
    from pathlib import Path
    from types import SimpleNamespace

    from verdantrock_leads.enrichment.fusion import WebsiteAdmissionProposal
    from verdantrock_leads.enrichment.http import SafeWebsiteClient
    from verdantrock_leads.lead_collection.bridges import session_at
    from verdantrock_leads.lead_collection.fusion import FusionService, RegistryObservation
    from verdantrock_leads.lead_collection.fusion_scoring import ScoringRules
    from verdantrock_leads.worker.contracts import WorkerError
    from verdantrock_leads.worker.runtime import Worker
    from verdantrock_leads.worker.service import WorkerService
    from verdantrock_leads.worker.sg_website import stage_website

    management, access, principal, _, clock = projection_review
    public_name = 'Independent Synthetic Company Pte Ltd'
    uen, dataset = '202600071A', 'd_c0650f23e94c42e7a20921f4c5b75c24'
    enterprise_id = stable_id('registered_entity','SG-ACRA',uen) if registry_candidate else str(uuid4())
    formal_names = {} if registry_candidate else {enterprise_id: public_name}
    access.formal_subject = formal_names.get

    records = []
    if registry_candidate:
        reg = RegistryObservation(case_id=str(uuid4()), uen=uen, name=public_name, industries=('23951',),
            observed_at=clock[0], expires_at=clock[0]+timedelta(days=25), revision='fixture-registry', status='evidence_usable',
            dataset_id=dataset)
        records.append(reg)
        fusion = FusionService(registry=lambda:(tuple(records),False), maps=lambda:((),False),
                               rules=ScoringRules(), clock=access.clock)
        formal = FormalLeadService(management, fusion.source, verify_owner=access.verify_owner,
                                   clock=access.clock, require_complete_profile=True)
        access.candidate_subject = lambda key:formal.website_candidate_name(principal,key,fusion.identity_source)

    proposal = WebsiteAdmissionProposal(enterprise_id=enterprise_id, pages=('https://permitted.test/',),
        identity_evidence_url='https://directory.test/registrant', public_company_name=public_name,
        terms_url='https://permitted.test/terms', rights_summary='Explicit permission for a bounded local website review.',
        registry_candidate=True if registry_candidate else None,
        fields=('website','email'), retain_days=15, expires_at=clock[0] + timedelta(days=20))
    worker = WorkerService.create(management.path.parent / 'worker.sqlite3', clock=access.clock)
    if registry_candidate:
        unverified = proposal.model_dump() | {'identity_evidence_url':'https://www.openstreetmap.org/way/1'}
        with pytest.raises(ValueError, match='independent_evidence_required'):
            WebsiteAdmissionProposal.model_validate(unverified)
        with pytest.raises(ApiError, match='website_projection_scope'):
            access.admission_subject(principal, proposal)
        formal.review_destination(principal, str(uuid4()), DestinationReview(dataset_id=dataset,
            review_reference='fixture registry name only',expires_at=clock[0]+timedelta(days=24),lead_fields=['name']))
        from fastapi import FastAPI
        from fastapi.responses import JSONResponse
        from fastapi.testclient import TestClient
        from verdantrock_leads.api.formal_lead_routes import install

        app = FastAPI()
        app.state.settings = SimpleNamespace()
        @app.exception_handler(ApiError)
        async def handled(_,error):
            return JSONResponse({'error':error.code},status_code=error.status)

        install(app, require=lambda _:lambda:principal, ok=lambda _,data:dict(
            api_version='lead-http.v1',request_id=str(uuid4()),data=data), service=formal,
            website_identity_source=fusion.identity_source)
        with TestClient(app) as client:
            path = f'/v1/formal-leads/{enterprise_id}/admission'
            result = client.get(path, params={'website_identity':True})
            assert result.json()['data'] == {'enterprise_id':enterprise_id,'name':public_name}
            assert client.get(path, params={'website_identity':True,'region':'sg_west_tile8'}).status_code == 422
        with pytest.raises(ApiError, match='website_projection_scope'):
            access.admission_subject(principal, proposal.model_copy(update={'registry_candidate':None}))
        records.append(RegistryObservation(case_id=str(uuid4()), uen='202600072A', name=public_name, industries=(),
            observed_at=reg.observed_at, expires_at=reg.expires_at, revision='separate-fixture', status='pending', dataset_id=dataset))
        with pytest.raises(ApiError, match='website_projection_scope'):
            access.admission_subject(principal, proposal)
        records.pop()
    assert access.admission_subject(principal, proposal) == public_name
    assert not access.formal_database.exists()
    with pytest.raises(ApiError, match='website_projection_scope'):
        access.admission_subject(principal, proposal.model_copy(update={'public_company_name': 'Different Company Pte Ltd'}))
    with monkeypatch.context() as workspace:
        workspace.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
        import dev_sg_website_review as native

        owner = SimpleNamespace(service=management, require_existing=access.verify_owner)
        workspace.setattr(native, '_targets', lambda *_, **__: (owner, None, None, worker))
        workspace.setattr(native, 'WebsiteEvidenceAccess', lambda *_, **__: access)
        workspace.setattr(native, '_listener', lambda _: (1, 1.0, 'DEV_LOCAL_NORMAL'))
        workspace.setattr(native, '_retention_ready', lambda _: False)
        result = native.native_website_admission(management.path.parent, {'port': 1}, 'review', (proposal,),
            lambda *_: pytest.fail('physical retention unavailable'), operation=str(uuid4()))
        workspace.setattr(native, '_retention_ready', lambda _: True)
        ready = native.native_website_admission(management.path.parent, {'port': 1}, 'status', (proposal,),
            lambda *_: pytest.fail('status must not ask for approval'))
    assert result == dict(state='blocked', eligible_subjects=0, rejected_sites=1,
                          reasons=['website_formal_retention_cleanup_required'], requests=0)
    assert ready == dict(state='review_required', eligible_subjects=1, rejected_sites=0, reasons=[], requests=0)
    assert not access.formal_database.exists()
    with monkeypatch.context() as unavailable:
        def interrupt_schema(*_):
            raise OSError('isolated init interruption')

        unavailable.setattr(Base.metadata, 'create_all', interrupt_schema)
        with pytest.raises(ApiError, match='website_projection_scope'):
            access.admit_reviewed_site(principal, str(uuid4()), proposal, worker=worker)
    assert not access.formal_database.exists()
    access.admit_reviewed_site(principal, str(uuid4()), proposal, worker=worker)
    with session_at(access.database) as session:
        assert session.get(Company, enterprise_id) is None
    with session_at(access.formal_database) as session:
        assert session.get(Company, enterprise_id).company_name == public_name
    assert worker.history() == []

    scope, _ = access.collection_preview(principal, enterprise_id, worker=worker)
    operation = str(uuid4())
    decision = access.review_collection(principal, operation, scope, worker=worker)
    assert decision['evidence_database'] == str(access.formal_database)
    assert access.collection_receipt(principal, enterprise_id, operation, worker=worker) == decision
    calls = []

    def fake_socket(url, _config):
        calls.append(url)
        clock[0] += timedelta(seconds=2)
        if url.endswith('/robots.txt'):
            return 200, 'text/plain', b'User-agent: *\nAllow: /'
        return 200, 'text/html', (f'<title>{public_name}</title><script type="application/ld+json">'
            f'{{"@type":"Organization","legalName":"{public_name}","address":{{"addressCountry":"SG"}},'
            '"email":"sales@permitted.test"}</script>').encode()

    monkeypatch.setattr(SafeWebsiteClient, '_pinned_https', staticmethod(fake_socket))
    monkeypatch.setattr('verdantrock_leads.enrichment.http.time.sleep', lambda _: None)
    executor = Worker(worker)
    assert executor.run_once(execution_id=stage_website(worker, access, decision))
    assert calls == list(scope.request_urls)
    clock[0] = max(clock[0], datetime.now(timezone.utc))
    monkeypatch.setattr('verdantrock_leads.enrichment.evidence.utcnow', access.clock)
    with session_at(access.formal_database, write=True) as session:
        fields = session.scalars(select(FieldEvidence).where(FieldEvidence.company_id == enterprise_id)).all()
        assert {field.field_name for field in fields} == {'website','email'}
        for field in fields:
            assert field.verification_status == 'pending'
            EvidenceManager(session).decide(field.evidence_id, 'accept', 'isolated-reviewer', 'Corroborated scoped website')
    assert {fact.field_value for fact in access.project(enterprise_id)} == {'https://permitted.test/','sales@permitted.test'}
    assert b'sales@permitted.test' in access.formal_database.read_bytes()
    if registry_candidate:
        [field] = access.admission_fields(enterprise_id, public_name)
        assert field.fact.value == 'sales@permitted.test' and not field.crm_source_permitted
        assert formal.list(principal)['total'] == 0
        records.clear()
    formal_names.clear()
    assert access.project(enterprise_id) == []
    with pytest.raises(ApiError, match='website_collection_rights_required'):
        access.collection_preview(principal, enterprise_id, worker=worker)
    with pytest.raises(WorkerError, match='source_rights'):
        access.verify_collection(decision, worker=worker)

    if registry_candidate:
        records.append(reg)
    else:
        formal_names[enterprise_id] = public_name
    if retention_end == 'expired':
        clock[0] += timedelta(days=15)
    elif retention_end == 'revoked':
        access.review_projection(principal, str(uuid4()), scope, revoke=True)
    else:
        access.review_projection(principal, str(uuid4()), scope)
    # The read gate does not depend on successful housekeeping.
    assert access.project(enterprise_id) == []
    with sqlite3.connect(access.formal_database) as con:
        con.execute("CREATE TRIGGER fail_purge BEFORE DELETE ON field_evidence BEGIN SELECT RAISE(ABORT, 'fixture'); END")
    assert access.sweep_formal_retention()['state'] == 'blocked'
    assert access.project(enterprise_id) == []
    if retention_end != 'revoked':
        current, _ = access.collection_preview(principal, enterprise_id, worker=worker)
        blocked = access.review_collection(principal, str(uuid4()), current, worker=worker)
        with pytest.raises(WorkerError, match='source_rights'):
            stage_website(worker, access, blocked)
        assert calls == list(scope.request_urls)
    with sqlite3.connect(access.formal_database) as con:
        con.execute('DROP TRIGGER fail_purge')
    assert access.sweep_formal_retention()['state'] == 'ready'
    with sqlite3.connect(access.formal_database) as con:
        for table in ('field_evidence', 'field_actions', 'company_facts', 'review_queue', 'enrichment_runs'):
            assert con.execute(f'SELECT count(*) FROM {table}').fetchone()[0] == 0
        assert con.execute('SELECT website, website_domain, email FROM companies').fetchone() == (None, None, None)
        assert con.execute('SELECT purged_sites FROM website_retention_audit').fetchall() == [(1,)]
    assert b'sales@permitted.test' not in access.formal_database.read_bytes()
    assert access.project(enterprise_id) == []


def test_fusion_website_authority_checks_exact_evidence_page_and_receipt(projection_review):
    management, access, principal, scope, _ = projection_review
    unapproved_page = scope.model_copy(update={'pages': scope.pages[:1]})
    access.review_projection(principal, str(uuid4()), unapproved_page)
    assert access.project(scope.enterprise_id) == []

    key = str(uuid4())
    approved = access.review_projection(principal, key, scope)
    with management.connect() as con:
        assert con.execute("SELECT 1 FROM audit WHERE target=? AND action=? AND result='success'",
                           (approved['id'], REVIEW)).fetchone()
    with management.connect(True) as con:
        con.execute('DELETE FROM commands WHERE operation_id=?', (key,))
    assert access.project(scope.enterprise_id) == []

    unbound_reviewer = scope.model_copy(update={'permission': scope.permission.model_copy(update={
        'grant': scope.permission.grant.model_copy(update={'reviewer': 'unbound'})})})
    with pytest.raises(ApiError, match='website_projection_scope'):
        access.review_projection(principal, str(uuid4()), unbound_reviewer)


@pytest.mark.parametrize(('response_mode', 'expected_status'), [
    ('allowed', 'completed'), ('robots_denied', 'failed'),
    ('revoked_in_flight', 'needs_reconciliation'), ('network_unknown', 'needs_reconciliation'),
])
def test_attended_website_worker_uses_exact_scoped_requests_and_content_free_ledger(
        projection_review, tmp_path, monkeypatch, response_mode, expected_status):
    import json
    from hashlib import sha256

    from verdantrock_leads.enrichment.http import SafeWebsiteClient
    from verdantrock_leads.lead_collection.bridges import session_at
    from verdantrock_leads.models import BusinessLocation, SourceRecord
    from verdantrock_leads.worker.contracts import WorkerError
    from verdantrock_leads.worker.runtime import Worker
    from verdantrock_leads.worker.service import WorkerService
    from verdantrock_leads.worker.sg_website import stage_website

    _, access, owner, scope, clock = projection_review
    with session_at(access.database, write=True) as session:
        location = BusinessLocation(company_id=scope.enterprise_id, latitude=1.3, longitude=103.8)
        session.add(location)
        session.flush()
        session.add(SourceRecord(company_id=scope.enterprise_id, location_id=location.id, source_provider='overture',
            source_record_id='fixture', source_version='fixture', source_license='CDLA-Permissive-2.0', dedupe_reason='fixture'))
    permission = scope.permission.model_copy(update={'grant': scope.permission.grant.model_copy(update={
        'fields': ['website', 'products']})})
    scope = scope.model_copy(update={'permission': permission})
    worker = WorkerService.create(tmp_path / 'worker.sqlite3', clock=access.clock)
    operation = str(uuid4())
    with pytest.raises(ApiError, match='website_collection_rights_required'):
        access.review_collection(owner, operation, scope, worker=worker)
    access.review_projection(owner, str(uuid4()), scope)
    approved = access.review_collection(owner, operation, scope, worker=worker)
    assert access.review_collection(owner, operation, scope, worker=worker) == approved
    with pytest.raises(WorkerError, match='authorization_scope'):
        stage_website(worker, access, dict(approved, scope_sha256='0'*64))

    home = b'<title>Synthetic Company Pte Ltd</title><a href="/unapproved">Other page</a>'
    details = b'''<p>We manufacture ready mix concrete. Unlicensed contact sales@synthetic.test</p>
        <script type="application/ld+json">{"@type":"Product","name":"Synthetic Precast Panels"}</script>'''
    robots = b'User-agent: *\nDisallow: ' + (b'/' if response_mode == 'robots_denied' else b'')
    replies = dict(zip(scope.request_urls, [(200, 'text/plain', robots),
        (200, 'text/html', home), (200, 'text/html; charset=utf-8', details)], strict=True))
    calls = []

    def fake_socket(url, _config):
        calls.append(url)
        clock[0] += timedelta(seconds=2)
        if response_mode == 'revoked_in_flight':
            access.review_projection(owner, str(uuid4()), scope, revoke=True)
        if response_mode == 'network_unknown':
            raise TimeoutError('sensitive raw exception')
        return replies[url]

    monkeypatch.setattr(SafeWebsiteClient, '_pinned_https', staticmethod(fake_socket))
    monkeypatch.setattr('verdantrock_leads.enrichment.http.time.sleep', lambda _: None)
    identity = stage_website(worker, access, approved)
    with pytest.raises(WorkerError, match='real_network_disabled'):
        Worker(worker).run_once()
    assert Worker(worker).run_once(execution_id=identity)
    assert worker.run(identity)['status'] == expected_status
    assert calls == list(scope.request_urls if response_mode == 'allowed' else scope.request_urls[:1])
    assert not Worker(worker).run_once(execution_id=identity)
    with worker.store.connect() as con:
        usage = con.execute('SELECT * FROM provider_usage WHERE run_id=? ORDER BY id', (identity,)).fetchall()
        observations = con.execute("SELECT checkpoint_json FROM worker_steps WHERE run_id=? "
            "AND step_key LIKE 'website-response:%' ORDER BY rowid", (identity,)).fetchall()
    assert len(usage) == len(calls)
    assert {row['status'] for row in usage} == ({'UNKNOWN'} if response_mode == 'network_unknown' else {'ok'})
    receipts = [json.loads(row[0]) for row in observations]
    observed_urls = calls if response_mode != 'network_unknown' else []
    assert [item['usage_id'] for item in receipts] == [row['id'] for row in usage[:len(observed_urls)]]
    for receipt, url in zip(receipts, observed_urls, strict=True):
        assert receipt['body_sha256'] == sha256(replies[url][2]).hexdigest()
        assert url not in str(receipt)
    with session_at(access.database) as session:
        facts = session.scalars(select(FieldEvidence).where(FieldEvidence.field_name.in_(['website', 'products']))).all()
        assert {row.field_name for row in facts} == ({'website', 'products'} if response_mode == 'allowed' else set())
        assert all(row.verification_status in {'pending', 'conflict'} for row in facts)
        assert all('sales@' not in row.field_value for row in facts)
        if response_mode == 'allowed':
            [product] = [row for row in facts if row.field_name == 'products']
            assert product.field_value == 'Synthetic Precast Panels'
            assert json.loads(product.notes)['locator'].endswith('/name')


def test_native_website_reviews_current_scope_and_reads_back_without_resending(projection_review, tmp_path, monkeypatch):
    from contextlib import nullcontext
    from pathlib import Path
    from shutil import copyfile
    from types import SimpleNamespace

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import dev_sg_website_review as native
    from verdantrock_leads.enrichment.http import SafeWebsiteClient
    from verdantrock_leads.lead_collection.bridges import session_at
    from verdantrock_leads.models import BusinessLocation, SourceRecord
    from verdantrock_leads.worker.service import WorkerService

    management, original, actor, scope, clock = projection_review
    database = tmp_path / 'leads.sqlite3'
    copyfile(original.database, database)
    with session_at(database, write=True) as session:
        location = BusinessLocation(company_id=scope.enterprise_id, latitude=1.3, longitude=103.8)
        session.add(location)
        session.flush()
        session.add(SourceRecord(company_id=scope.enterprise_id, location_id=location.id, source_provider='overture',
            source_record_id='fixture', source_version='fixture', source_license='CDLA-Permissive-2.0', dedupe_reason='fixture'))

    access = WebsiteEvidenceAccess(management, database, verify_owner=original.verify_owner, clock=original.clock)
    owner = SimpleNamespace(service=management, require_existing=lambda _: original.verify_owner(None),
        _current=original.verify_owner, _reusable=lambda *_: True)
    worker = WorkerService.create(tmp_path / 'worker.sqlite3', clock=original.clock)
    connection = {'port': 1}
    monkeypatch.setattr(native, '_targets', lambda *_, **__: (owner, None, None, worker))
    monkeypatch.setattr(native, 'idle_or_safe_start', lambda *_: nullcontext())
    monkeypatch.setattr(native, 'validate_local', lambda _: connection)
    monkeypatch.setattr(native, '_listener', lambda _: (1, 1.0, 'DEV_LOCAL_NORMAL'))
    # A constant fixture clock does not grant more time or rights to a real request.
    monkeypatch.setattr(native, 'WebsiteEvidenceAccess', lambda *_, **__: access)
    monkeypatch.setattr('verdantrock_leads.enrichment.http.time.sleep', lambda _: None)

    calls = []

    def fake_socket(url, _config):
        calls.append(url)
        clock[0] += timedelta(seconds=2)
        if url.endswith('/robots.txt'):
            return 200, 'text/plain', b'User-agent: *\nAllow: /'
        return 200, 'text/html', b'<title>Synthetic Company Pte Ltd</title><p>We manufacture ready mix concrete.</p>'

    monkeypatch.setattr(SafeWebsiteClient, '_pinned_https', staticmethod(fake_socket))

    def run(action, operation=None, dialog=lambda *_: pytest.fail('unexpected native review')):
        return native.native_website(tmp_path, connection, action, scope.enterprise_id, dialog, operation=operation)

    with pytest.raises(ApiError, match='website_collection_rights_required'):
        run('collect', str(uuid4()))
    assert calls == [] and worker.history() == []
    assert native.native_website_batch(tmp_path, connection, 'status', None) == {
        'state':'website_collection_rights_required','eligible_sites':0,'requests':0}
    access.review_projection(actor, str(uuid4()), scope)
    assert native.native_website_batch(tmp_path, connection, 'status', None) == {
        'state':'ready','eligible_sites':1,'requests':3}
    assert native.native_website_batch(tmp_path, connection, 'collect', lambda *_: 7,
                                       operation=str(uuid4())) == {'state':'cancelled'}
    assert run('status') == {'state': 'ready', 'requests': 3}
    assert run('collect', str(uuid4()), lambda *_: 7) == {'state': 'cancelled'}

    def revoke_after_prompt(_, prompt, title, flags):
        assert set(scope.pages) <= set(prompt.splitlines()) and '3 次计量请求' in prompt
        access.review_projection(actor, str(uuid4()), scope, revoke=True)
        return 6

    with pytest.raises(ApiError, match='website_collection_rights_required'):
        run('collect', str(uuid4()), revoke_after_prompt)
    assert calls == [] and worker.history() == []
    permission = scope.permission.model_copy(update={'grant': scope.permission.grant.model_copy(update={'fields':['website']})})
    scope = scope.model_copy(update={'permission':permission})
    access.review_projection(actor, str(uuid4()), scope)
    operation = str(uuid4())
    receipt = run('collect', operation, lambda *_: 6)
    assert receipt['state'] == 'completed' and receipt['fields'] > 0 and receipt['requests'] == 3
    assert run('receipt', operation) == run('collect', operation) == receipt
    assert calls == list(scope.request_urls)
    assert run('receipt', str(uuid4())) == {'state': 'approval_missing'}
    batch = str(uuid4())
    batch_result = native.native_website_batch(tmp_path, connection, 'collect', lambda *_: 6, operation=batch)
    assert batch_result['state'] == 'completed' and batch_result['completed_sites'] == 1
    assert native.native_website_batch(tmp_path, connection, 'collect', None, operation=batch) == batch_result
    assert calls == list(scope.request_urls)*2

    from verdantrock_leads.enrichment.fusion import WebsiteAdmissionProposal

    proposal = WebsiteAdmissionProposal(enterprise_id=scope.enterprise_id, pages=('https://first-party.test/',),
        identity_evidence_url='https://registry.test/company', terms_url='https://first-party.test/terms',
        rights_summary='Explicit first-party permission for local business profile review.',
        fields=('website', 'email'), retain_days=15, expires_at=clock[0] + timedelta(days=20))
    unknown = proposal.model_copy(update={'enterprise_id': str(uuid4())})
    proposals = (proposal, unknown)
    assert native.native_website_admission(tmp_path, connection, 'status', proposals, None) == {
        'state': 'review_required', 'eligible_subjects': 1, 'rejected_sites': 1,
        'reasons': ['website_projection_scope'], 'requests': 0}
    assert native.native_website_admission(tmp_path, connection, 'review', proposals, lambda *_: 7,
        operation=str(uuid4())) == {'state': 'cancelled', 'requests': 0}
    assert len(access.collection_cohort(actor, worker=worker)) == 1

    def approve(_, prompt, *_args):
        assert proposal.terms_url in prompt and proposal.identity_evidence_url in prompt
        return 6

    assert native.native_website_admission(tmp_path, connection, 'review', proposals, approve,
        operation=str(uuid4())) == {'state': 'partial', 'reviewed_sites': 1, 'rejected_sites': 1,
                                   'reasons': ['website_projection_scope'], 'requests': 0}
    assert calls == list(scope.request_urls)*2 and len(worker.history()) == 2
