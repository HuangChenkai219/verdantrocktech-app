from datetime import datetime, timedelta, timezone

import pytest

from verdantrock_leads.lead_collection.contracts import LeadView, stable_id
from verdantrock_leads.lead_collection.errors import LeadError
from verdantrock_leads.lead_collection.fusion import FusionQuery, FusionService, RegistryObservation
from verdantrock_leads.lead_collection.fusion_scoring import ScoringRules


NOW = datetime(2026, 11, 29, tzinfo=timezone.utc)
UAL = '202612345A'
UBL = '202612346B'


def registration(case='r1', uen=UAL, name='Synthetic Concrete Pte Ltd', **updates):
    return RegistryObservation(**(dict(case_id=case, uen=uen, name=name, industries=('23951',),
        observed_at=NOW-timedelta(days=2), expires_at=NOW+timedelta(days=1),
        revision='snapshot-v1', status='evidence_usable', synthetic=True) | updates))


def place(identifier='p1', **updates):
    return LeadView(**(dict(id=identifier, kind='map_place', provider='overture', country_code='SG',
        source_record_id=identifier, source_version='map-v1', fields={'company_name':'Synthetic Concrete Pte Ltd'},
        geometry={'type':'Point','coordinates':[103.85,1.28]}, review_status='pending', confirmations={},
        attribution='Synthetic map attribution', synthetic=True,
        permitted_destinations=['map_api:provenance','map_api:company_name','map_api:geometry',
                                'map_api:association','map_display']) | updates))


def application(registrations, places, relationships=(), config=None):
    return FusionService(registry=lambda:(tuple(registrations),False), maps=lambda:(tuple(places),False),
        relationships=lambda:tuple(relationships), clock=lambda:NOW, rules=config or ScoringRules())


def reviewed(case, place_id, **updates):
    return dict(candidate_id=case,place_id=place_id,relationship_id=f'{case}/{place_id}',
        status='confirmed',source_versions=['snapshot-v1','map-v1'],
        permission=dict(place_provider='overture',persistence='permitted',review='permitted',
                        basis_url='https://example.test/rules',basis_reference='synthetic approved scope',
                        reviewer='fixture',reviewed_at=NOW-timedelta(days=1),expires_at=NOW+timedelta(days=1))) | updates


def test_dual_modes_reuse_enterprise_namespace_and_preserve_many_places():
    regs = [registration(), registration('r2'), registration('r3', UBL)]
    maps = [place(), place('p2')]
    links = [reviewed('r1','p1'), reviewed('r2','p2')]
    app = application(regs,maps,links)
    for mode in ('registry_first','map_first'):
        result = app.query(FusionQuery(mode=mode))
        assert result['total'] == 2
        first = next(x for x in result['items'] if x['status']=='consistent')
        assert first['enterprise_id'] == stable_id('registered_entity','SG-ACRA',UAL)
        assert {p['id'] for p in first['locations']} == {'p1','p2'}
        assert {r['id'] for r in first['source_observations']} == {'r1','r2','p1','p2'}
        assert all(p['precision']=='source_coordinates' for p in first['locations'])
        assert app.detail(first['id'])['enterprise_id']==first['enterprise_id']


def test_daily_map_enforces_formal_scope_before_paging_and_keeps_conflicting_claims():
    first, other = registration(), registration('r2', UBL)
    confirmed = [reviewed('r1','p1')]
    service = application([first, other], [place(),place('p2')], confirmed)
    calls = []
    def lookup(*, enterprise_ids, case_ids):
        calls.append((enterprise_ids, case_ids))
        return [r for r in [first, other] if r.enterprise_id in enterprise_ids or r.case_id in case_ids], False
    service.registry_lookup = lookup
    selected = frozenset([first.enterprise_id])
    assert not service.query(FusionQuery(), map_enterprises=frozenset())['items']
    assert not calls
    page = service.query(FusionQuery(limit=1), map_enterprises=selected)
    assert page['total'] == 1 and page['next_offset'] is None
    assert page['items'][0]['enterprise_id'] == first.enterprise_id
    assert [site['id'] for site in page['items'][0]['locations']] == ['p1']
    confirmed.append(reviewed('r2','p1'))
    page = service.query(FusionQuery(), map_enterprises=selected)
    assert calls[-1] == (selected, {'r1','r2'})
    assert len(page['items']) == 1 and not page['items'][0]['locations']
    assert service.query(FusionQuery())['total'] > 1


def test_name_only_recommendation_does_not_place_registry_enterprise_on_map():
    rows = application([registration()],[place()]).query(FusionQuery())['items']
    registry = next(row for row in rows if row['enterprise_id'])
    discovery = next(row for row in rows if row['enterprise_id'] is None)
    assert registry['status']=='pending_match' and registry['locations']==[]
    assert registry['matches'][0]['score_kind']=='ranking_not_probability'
    assert discovery['locations'][0]['longitude']==103.85
    assert not discovery['can_admit'] and not registry['can_admit']


def test_visible_address_of_a_current_confirmed_place_is_for_review_only():
    reg = registration(rights_revision='active-registry-rights', review_revision='active-registry-review')
    base_place = place()
    mapped = base_place.model_copy(update={
        'fields': dict(base_place.fields, address='31 Synthetic Road'),
        'permitted_destinations': [*base_place.permitted_destinations, 'map_api:address'],
        'persistence': {'policy_hash': 'active-map-policy'},
    })
    relation = reviewed(reg.case_id, mapped.id, registry_rights=reg.rights_revision,
                        registry_review=reg.review_revision, map_policy='active-map-policy')
    source = application([reg], [mapped], [relation]).source(reg.enterprise_id)
    assert source['address_observed_for_review'] is True
    assert not source['address_attribution_pending']
    assert 'qualification_fields' not in source and '31 Synthetic Road' not in str(source)

    withheld = mapped.model_copy(update={'permitted_destinations': base_place.permitted_destinations})
    assert not application([reg],[withheld],[relation]).source(reg.enterprise_id)['address_observed_for_review']
    assert not application([reg],[withheld]).source(reg.enterprise_id)['address_attribution_pending']
    stale = dict(relation, map_policy='previous-map-policy')
    assert not application([reg],[mapped],[stale]).source(reg.enterprise_id)['address_observed_for_review']

    candidate = application([reg], [mapped]).source(reg.enterprise_id)
    assert candidate['address_attribution_pending'] and not candidate['address_observed_for_review']
    assert 'qualification_fields' not in candidate and '31 Synthetic Road' not in str(candidate)
    other = registration('another-r1', uen=UBL, rights_revision='alternate-rights', review_revision='alternate-review')
    other_link = dict(relation,candidate_id=other.case_id,registry_rights=other.rights_revision,
                      registry_review=other.review_revision)
    assert not application([reg,other],[mapped],[other_link]).source(reg.enterprise_id)['address_attribution_pending']


def test_admission_website_lookup_is_private_and_requires_current_legal_identity():
    current = registration(synthetic=False)
    synthetic = registration('synthetic', uen=UBL)
    calls = []
    app = application([current, synthetic], [])

    def lookup(identity, name):
        calls.append((identity, name))
        return ['fixture field']

    app.admission_website = lookup
    assert app.query(FusionQuery())['total'] == 2 and not calls
    assert app.source(current.enterprise_id)['qualification_fields'] == ['fixture field']
    assert 'qualification_fields' not in app.source(synthetic.enterprise_id)
    assert calls == [(current.enterprise_id, current.name)]


@pytest.mark.parametrize(('new_digest','previous_status','previous_expired','confirmed'), [
    ('same', 'evidence_usable', False, True),
    ('changed', 'evidence_usable', False, False),
    ('same', 'rejected', False, False),
    ('same', 'evidence_usable', True, False),
])
def test_new_wide_registry_duplicate_preserves_only_current_identical_review(
        new_digest, previous_status, previous_expired, confirmed):
    old = registration(status=previous_status, registration_fingerprint='same',
                       expires_at=NOW if previous_expired else NOW+timedelta(days=1))
    pending = registration('wide', status='pending', registration_fingerprint=new_digest,
                           observed_at=NOW-timedelta(days=1))
    app = application([pending, old], [place()], [reviewed(old.case_id, 'p1')])
    source = app.source(old.enterprise_id)
    assert source['identity_confirmed'] is confirmed
    visible = app.detail(old.enterprise_id)
    assert visible['candidate_id'] == (old.case_id if confirmed else pending.case_id)
    if not previous_expired:
        assert {'r1','wide'} <= {item['id'] for item in visible['source_observations']}


def test_exact_current_cross_map_venue_has_one_pin_two_sources_and_separate_lookup():
    fields={'company_name':'Synthetic Concrete Pte Ltd','address':'31 Synthetic Road'}
    allowed=[*place().permitted_destinations,'map_api:address']
    osm=place('osm-one',provider='osm',fields=fields,permitted_destinations=allowed)
    overture=place('overture-one',fields=fields,permitted_destinations=allowed,
        geometry={'type':'Point','coordinates':[103.85005,1.28005]})
    app=application([], [osm,overture])
    row,=app.query(FusionQuery(mode='map_first'))['items']
    assert row['id']==osm.id and len(row['locations'])==1 and row['enterprise_id'] is None
    assert {source['provider'] for source in row['source_observations']}=={'osm','overture'}
    assert app.detail(overture.id)['id']==overture.id
    closed=overture.model_copy(update={'permitted_destinations':list(set(allowed)-{'map_api:address'})})
    assert application([], [osm,closed]).query(FusionQuery())['total']==2
    ambiguous=overture.model_copy(update={'id':'overture-two'})
    assert application([], [osm,overture,ambiguous]).query(FusionQuery())['total']==3


def test_confirmed_place_keeps_unreviewed_peer_provenance_without_admission_rights():
    reg=registration()
    fields=dict(company_name=reg.name,address='31 Synthetic Road')
    allowed=[*place().permitted_destinations,'map_api:address']
    osm=place('osm-one',provider='osm',fields=fields,permitted_destinations=allowed)
    peer=place('overture-one',fields=fields,permitted_destinations=allowed)
    link=reviewed(reg.case_id,osm.id)
    link['permission']['place_provider']='osm'
    baseline=application([reg],[osm],[link]).source(reg.enterprise_id)
    app=application([reg],[osm,peer],[link])
    row,=app.query(FusionQuery(mode='map_first'))['items']
    assert [location['id'] for location in row['locations']]==[osm.id]
    assert next(obs for obs in row['source_observations'] if obs['id']==peer.id)['coincident_unreviewed']
    assert app.source(reg.enterprise_id)==baseline
    assert app.detail(peer.id)['enterprise_id'] is None

    ambiguous=peer.model_copy(update={'id':'another-overture'})
    assert application([reg],[osm,peer,ambiguous],[link]).query(FusionQuery())['total']==3
    reduced=peer.model_copy(update={'permitted_destinations':list(set(allowed)-{'map_api:address'})})
    assert application([reg],[osm,reduced],[link]).query(FusionQuery())['total']==2
    second=registration('r2',UBL)
    distinct=application([reg,second],[osm,peer],[link,reviewed(second.case_id,peer.id)])
    assert {r['enterprise_id'] for r in distinct.query(FusionQuery())['items']}=={reg.enterprise_id,second.enterprise_id}


def test_website_port_accepts_canonical_registry_identity_and_redacts_expired_evidence():
    from verdantrock_leads.enrichment.fusion import WebsiteFieldObservation

    reg = registration(synthetic=False)
    expired = WebsiteFieldObservation(evidence_id='old', field_name='products', field_value='Ready mix concrete',
        source_url='https://example.test/', observed_at=NOW-timedelta(days=2), expires_at=NOW,
        business_location_id=None, permission_id='permission')
    current = expired.model_copy(update=dict(evidence_id='approval', field_name='website',
        field_value='https://example.test/', expires_at=NOW+timedelta(days=1)))
    app = application([reg,registration('synthetic', UBL)], [])
    requested = []

    def website(identity):
        requested.append(identity)
        return [expired, current] if identity == reg.enterprise_id else []

    app.website = website
    row = app.detail(reg.enterprise_id)
    assert requested == [reg.enterprise_id]
    assert row['website'] == 'https://example.test/'
    assert [record['id'] for record in row['source_observations']] == [reg.case_id, 'approval']
    assert next(dim for dim in row['value']['dimensions'] if dim['key']=='products')['points'] is None
    assert not app.source(reg.enterprise_id)['commercial_relevance']


def test_current_scoring_uses_formal_website_evidence_without_copying_it_to_history():
    from verdantrock_leads.enrichment.fusion import WebsiteFieldObservation

    reg = registration(synthetic=False, rights_revision='registry-rights')
    app = application([reg], [])
    baseline = app._registry_row(reg,[reg],[],[],'single_source',NOW,map_scope=[])
    scoped = WebsiteFieldObservation(evidence_id='limited-proof', field_name='products',
        field_value='We supply ready-mix concrete', source_url='https://fixture.test/products',
        observed_at=NOW-timedelta(days=1), expires_at=NOW+timedelta(hours=1),
        transient_only=True, business_location_id=None, permission_id='isolated-rights')
    app.website = lambda _: [scoped]
    current = app._registry_row(reg,[reg],[],[],'single_source',NOW,map_scope=[])
    assert current['value']['score'] > baseline['value']['score']
    assert current['_score_snapshot'] == baseline['_score_snapshot']


@pytest.mark.parametrize(('claim', 'fit'), [
    ('No ready mix concrete, precast concrete, or spun pile', False),
    ('We don’t supply ready-mix concrete', False),
    ('Ready-mix concrete is not available', False),
    ('We sell bricks instead of ready-mix concrete', False),
    ('We use unready mix concretes', False),
    ('本公司不生产混凝土或管桩', False),
    ('No ready mix concrete, but we sell spun piles', True),
    ('Not only precast concrete', True),
    ('We supply ready-mix concrete', True),
    ('不生产混凝土，但是供应矿物掺合料', False),
    ('不生产混凝土，但是生产复合胶凝材料', True),
])
def test_product_points_require_positive_in_scope_website_evidence(claim, fit):
    from verdantrock_leads.enrichment.fusion import WebsiteFieldObservation

    reg = registration(synthetic=False)
    app = application([reg], [])
    evidence = WebsiteFieldObservation(evidence_id='product',field_name='products',field_value=claim,
        source_url='https://example.test/products',observed_at=NOW-timedelta(days=1),expires_at=NOW+timedelta(days=1),
        business_location_id=None,permission_id='synthetic-test-permission')
    app.website = lambda identity: [evidence] if identity == reg.enterprise_id else []
    row = app.detail(reg.enterprise_id)
    product, = [part for part in row['value']['dimensions'] if part['key'] == 'products']
    assert (product['state'],product['points']) == (('verified',25) if fit else ('unknown',None))
    assert not app.source(reg.enterprise_id)['commercial_relevance']


def test_enterprise_detail_uses_targeted_registry_and_preserves_place_conflicts():
    selected = registration(synthetic=False)
    other = registration('r2', UBL, synthetic=False)
    site = place(synthetic=False)
    app = application([selected, other], [site], [reviewed('r1', 'p1'), reviewed('r2', 'p1')])
    requested = []

    def registry_lookup(*, enterprise_ids, case_ids):
        assert enterprise_ids == {selected.enterprise_id}
        assert case_ids == {'r1', 'r2'}
        return (selected, other), False

    def unrelated_batch():
        raise AssertionError('Single enterprise detail must not read the registry list')

    app.registry = unrelated_batch
    app.registry_lookup = registry_lookup
    app.website = lambda identity: requested.append(identity) or ()

    row = app.detail(selected.enterprise_id)
    assert row['candidate_id'] == selected.case_id
    assert row['status'] == 'conflict' and row['locations'] == []
    assert not row['can_admit']
    assert requested == [selected.enterprise_id]


def test_place_detail_surfaces_authorized_registry_suggestions_without_confirming_them():
    regs = [registration(synthetic=False, rights_revision='active-rights'),
            registration('test-r', UBL), registration('expired-r', UBL, expires_at=NOW)]
    osm = place(provider='osm', synthetic=False, source_license='ODbL-1.0', storage_scope='isolated_business',
                persistence={'committed': True, 'partition': 'odbl', 'policy_hash': 'active-map-rights'})
    app = application(regs, [osm])
    detail = app.detail(osm.id)
    [suggestion] = detail['registry_suggestions']
    assert suggestion['candidate_id'] == 'r1'
    assert suggestion['level'] == 'needs_review' and suggestion['can_review']
    assert 'uen' not in suggestion and not detail['can_admit']
    assert app.query(FusionQuery(mode='map_first'))['items'][0].get('registry_suggestions') is None
    expired = app.clock() + timedelta(days=2)
    app.clock = lambda: expired
    assert app.detail(osm.id)['registry_suggestions'] == []


def test_automatic_admission_uses_only_confirmed_classified_business_places():
    reg = registration(rights_revision='rights-v1', review_revision='review-v1')
    site = place(industries=['ready_mix_concrete'],persistence={'policy_hash':'map-policy'},
        permitted_destinations=[*place().permitted_destinations,'map_api:business_evidence','map_api:industry'])
    relation = reviewed(reg.case_id,site.id,registry_rights=reg.rights_revision,
        registry_review=reg.review_revision,map_policy='map-policy')
    unrelated = registration('r2',UBL)
    rules = ScoringRules(map_category_priority={'ready_mix_concrete':'P1'})
    app = application([reg,unrelated],[site],[relation],config=rules)

    def lookup(*, enterprise_ids=(), case_ids=()):
        return [row for row in (reg,unrelated) if row.enterprise_id in enterprise_ids or row.case_id in case_ids],False

    app.registry_lookup = lookup
    cohort = app.admission_cohort(100)
    assert set(cohort)=={reg.enterprise_id}
    assert cohort[reg.enterprise_id]['automatic_commercial_relevance']
    app.maps=lambda:([site.model_copy(update={'industries':[]})],False)
    assert not app.admission_cohort(100)[reg.enterprise_id]['automatic_commercial_relevance']
    app.maps=lambda:([site],True)
    with pytest.raises(LeadError,match='database_unavailable'):
        app.admission_cohort(100)


def test_redaction_precedes_match_filter_and_score_and_links_expire():
    regs = [registration(),registration('retired',UBL, expires_at=NOW)]
    maps = [place(),place('blocked',fields={'company_name':'Hidden unique secret'},
                       permitted_destinations=['odbl_review_only'])]
    links = [reviewed('r1','p1',source_versions=['obsolete','map-v1'])]
    app = application(regs,maps,links)
    payload = app.query(FusionQuery())
    reg = next(row for row in payload['items'] if row['enterprise_id'])
    assert reg['status']=='pending_match' and reg['locations']==[]
    assert 'Hidden unique secret' not in str(payload)
    assert 'retired' not in str(payload)
    assert app.query(FusionQuery(text='Hidden unique secret'))['total']==0
    assert app.query(FusionQuery(bbox=(103,1,104,2)))['total']==1


def test_conflicting_registered_identity_never_merges_and_keeps_source_observations():
    other = place(registration={'uen':UBL},permitted_destinations=place().permitted_destinations+['map_api:registration'])
    reg = application([registration()],[other],[reviewed('r1','p1')]).query(FusionQuery())['items'][0]
    assert reg['status']=='conflict' and reg['locations']==[]
    assert reg['matches'][0]['conflict_fields']==['registration_identifier']


def test_independent_scores_recalculate_and_keep_missing_distinct_from_no_fit():
    reg = registration()
    app = application([reg],[])
    row = app.query(FusionQuery())['items'][0]
    value = {d['key']:d for d in row['value']['dimensions']}
    assert value['industry']['points']==30
    assert value['products']['points'] is None and value['products']['state']=='unknown'
    weakened = application([registration(industries=())],[]).query(FusionQuery())['items'][0]
    assert weakened['confidence']['score'] < row['confidence']['score']
    assert weakened['value']['score'] < row['value']['score']
    expired = application([registration(expires_at=NOW)],[])
    assert expired.query(FusionQuery())['items']==[]
    assert row['confidence']['score'] != row['value']['score']
    assert row['confidence']['ruleset']==row['value']['ruleset']


def test_map_only_rights_block_commercial_location_points_and_failures_keep_registry():
    limited = place(provider='osm')
    row = application([], [limited]).query(FusionQuery())['items'][0]
    assert row['locations'][0]['longitude'] == 103.85
    points = next(x for x in row['value']['dimensions'] if x['key']=='location')
    assert points['state']=='restricted' and points['points'] is None

    def unavailable():
        raise LeadError('database_unavailable')

    app = application([registration()], [])
    app.maps = unavailable
    result = app.query(FusionQuery())
    assert result['providers']['map']=='unavailable' and result['partial']
    assert result['items'][0]['status']=='single_source'
