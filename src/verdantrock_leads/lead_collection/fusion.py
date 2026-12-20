"""Current, destination-scoped SG discovery views. Collection stays in Worker."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Literal

from pydantic import Field, field_validator

from ..b2b_sources.acra.adapter import valid_uen
from ..b2b_sources.acra.collection_plan import INDUSTRIES
from ..b2b_sources.models import SafeModel
from ..cleaning import normalize_match_text
from .contracts import LeadQuery, LeadView, RelationshipPermission, fingerprint, stable_id
from .cross_source import _name_parts, _text, pair
from .errors import LeadError
from .fusion_scoring import assess, supports_application

Mode = Literal['map_first','registry_first']
MatchStatus = Literal['single_source','pending_match','consistent','conflict','unconfirmed']
LocationPrecision = Literal['verified_location','source_coordinates','estimated','registered_address','unknown']
REGISTRY_OBSERVATION_CAP = 5_000
PLACE_OBSERVATION_CAP = 200
REGISTRY_ATTRIBUTION = 'Accounting and Corporate Regulatory Authority (ACRA) via data.gov.sg'


class FusionQuery(SafeModel):
    country_code: Literal['SG'] = 'SG'
    mode: Mode = 'registry_first'
    text: str | None = Field(default=None, max_length=200)
    region: str | None = Field(default=None, max_length=100)
    industry: str | None = Field(default=None, max_length=100)
    status: MatchStatus | None = None
    min_value: int | None = Field(default=None, ge=0, le=100)
    location_precision: LocationPrecision | None = None
    bbox: tuple[float,float,float,float] | None = None
    offset: int = Field(default=0, ge=0, le=10000)
    limit: int = Field(default=50, ge=1, le=100)

    @field_validator('bbox')
    @classmethod
    def validate_bounds(cls, value):
        return LeadQuery.bounds(value)


@dataclass(frozen=True)
class RegistryObservation:
    case_id: str
    uen: str
    name: str
    industries: tuple[str, ...]
    observed_at: datetime
    expires_at: datetime
    revision: str
    status: str
    dataset_id: str | None = None
    legacy_lead_id: str | None = None
    rights_revision: str | None = None
    review_revision: str | None = None
    synthetic: bool = False
    registration_fingerprint: str | None = None

    @property
    def enterprise_id(self):
        return stable_id('registered_entity','SG-ACRA',self.uen)

    def view(self):
        return LeadView(id=self.case_id, kind='registry_candidate', provider='sg_acra',
            source_record_id=self.case_id, source_version=self.revision, country_code='SG',
            fields={'company_name':self.name}, registration={'uen':self.uen}, review_status=self.status,
            confirmations={}, attribution=REGISTRY_ATTRIBUTION, permitted_destinations=[], synthetic=self.synthetic)


def permitted_place(row):
    """Redact before matching, filters, aggregation and scores."""
    permissions = set(row.permitted_destinations)
    if (row.provider not in {'osm','overture'} or row.country_code != 'SG'
        or not {'map_api:provenance','map_api:company_name'} <= permissions
        or not row.fields.get('company_name') or not row.attribution):
        return None
    return row.model_copy(update=dict(
        fields={k:v for k,v in row.fields.items() if f'map_api:{k}' in permissions},
        region=row.region if 'map_api:region' in permissions else None,
        industries=row.industries if 'map_api:industry' in permissions else [],
        geometry=row.geometry if {'map_api:geometry','map_display'} <= permissions else None,
        registration=row.registration if 'map_api:registration' in permissions else None))


def _coordinates(place):
    geometry = place.geometry or {}
    values = geometry.get('coordinates')
    if (geometry.get('type')=='Point' and isinstance(values,(list,tuple)) and len(values)==2
        and all(type(value) in (int,float) and math.isfinite(value) for value in values)
        and -180 <= values[0] <= 180 and -90 <= values[1] <= 90):
        return values[0], values[1]
    return None, None


def _location(place, reviewed=False):
    longitude, latitude = _coordinates(place)
    if longitude is None:
        precision = 'unknown'
    elif place.coordinate_kind in {'bbox_center','approximate','geocoded','centroid'}:
        precision = 'estimated'
    elif place.coordinate_kind == 'registered_address':
        precision = 'registered_address'
    else:
        # A review verifies the entity/place link, not its coordinate accuracy.
        precision = 'source_coordinates'
    return dict(id=place.id,name=place.fields['company_name'],region=place.region,latitude=latitude,
        longitude=longitude,precision=precision,provider=place.provider,attribution=place.attribution,
        source_url=place.source_url,address=place.fields.get('address'),relationship_reviewed=reviewed)


def _coincident_places(places):
    """Group only unique, rights-filtered observations with matching venue details."""
    candidates = defaultdict(list)
    for place in places:
        if (not {'map_api:address','map_api:association'} <= set(place.permitted_destinations)
                or place.coordinate_kind in {'bbox_center','approximate','geocoded','centroid','registered_address'}):
            continue
        name, address = (_text(place.fields.get(field)) for field in ('company_name','address'))
        longitude, latitude = _coordinates(place)
        if not name or len(address.split())<3 or not any(char.isdecimal() for char in address) or longitude is None:
            continue
        candidates[(name,address,place.synthetic)].append((place,longitude,latitude))
    matched = {}
    for values in candidates.values():
        if len(values)!=2:
            continue
        (first,lon_a,lat_a),(second,lon_b,lat_b) = values
        if {first.provider,second.provider}!={'osm','overture'} or math.hypot(lon_a-lon_b,lat_a-lat_b)>0.0002:
            continue
        if first.registration and second.registration and first.registration!=second.registration:
            continue
        matched[first.id]=second
        matched[second.id]=first
    return matched


def _relationship_support(record, reg, place, now):
    if (record['status']!='confirmed' or 'map_api:association' not in place.permitted_destinations
        or reg.synthetic != place.synthetic or record['source_versions'] != [reg.revision,place.source_version]):
        return False
    if 'registry_rights' in record and (
            not reg.rights_revision or record['registry_rights']!=reg.rights_revision
            or record.get('registry_review')!=reg.review_revision
            or reg.status!='evidence_usable' or not record.get('map_policy')
            or record['map_policy']!=(place.persistence or {}).get('policy_hash')):
        return False
    try:
        authorization = RelationshipPermission.model_validate(record['permission'])
    except (KeyError,ValueError):
        return False
    return (authorization.place_provider==place.provider
        and authorization.persistence==authorization.review=='permitted'
        and authorization.reviewed_at <= now
        and (authorization.expires_at is None or now < authorization.expires_at))


def _visible_match(registration, place):
    item = pair(registration,place)
    if item is None:
        return None
    conflict = bool(item['conflict_fields'])
    corroborated = (item['registration_comparison']=='same_scoped_identifier'
        or (item['scores']['name'] or 0) >= 92 and (item['scores']['address'] or 0) >= 90)
    return {k:item[k] for k in ('place_id','place_provider','source_version','scores','score_kind',
            'match_fields','conflict_fields','evidence','reasons','ruleset')} | dict(place_name=place.fields['company_name'],
        level='conflict' if conflict else 'high_confidence_candidate' if corroborated else 'needs_review')


def reviewable_osm_pair(registration, place, now):
    receipt = place.persistence or {}
    return bool(place.provider=='osm' and not place.synthetic and not registration.synthetic
        and place.source_license=='ODbL-1.0' and place.storage_scope=='isolated_business'
        and receipt.get('committed') and receipt.get('partition')=='odbl' and receipt.get('policy_hash')
        and registration.rights_revision and registration.observed_at <= now < registration.expires_at)


def _place_ref(place):
    return dict(provider=place.provider,id=place.id,version=place.source_version,attribution=place.attribution)


class FusionService:
    def __init__(self, *, registry, maps, rules, relationships=lambda:(), website=lambda _:(),
                 admission_available=lambda _:False, clock=lambda:datetime.now(timezone.utc), registry_lookup=None,
                 admission_website=lambda *_:()):
        self.registry, self.maps, self.relationships = registry, maps, relationships
        self.rules, self.website, self.clock = rules, website, clock
        self.admission_available = admission_available
        self.registry_lookup = registry_lookup
        self.admission_website = admission_website

    def _read(self, *, detail_id=None, source_ids=None, scoring_history=False, relationship_snapshot=None,
              include_admission_website=True, map_enterprises=None):
        now = self.clock()
        map_unavailable = False
        try:
            locations, map_partial = self.maps()
            links = tuple(self.relationships()) if relationship_snapshot is None else relationship_snapshot
        except LeadError:
            locations, map_partial, links, map_unavailable = (), True, (), True
        locations = tuple(locations)
        maps = {p.id:p for raw in locations[:PLACE_OBSERVATION_CAP] if (p:=permitted_place(raw)) is not None}
        map_detail = detail_id if detail_id in maps else None
        render_registry = source_ids is None
        if detail_id is not None and map_detail is None and self.registry_lookup is not None:
            source_ids = {detail_id}
        # Include every confirmed relationship when checking conflicts, but render only
        # the requested enterprises. An empty selection must never expand to the registry.
        if callable(map_enterprises):
            # Only a confirmed relationship can produce a map pin. Resolve these few
            # cases first; the ordinary pass below still checks all competing claims.
            linked = {link['candidate_id'] for link in links if link['status']=='confirmed'}
            if linked:
                observed, incomplete = self.registry_lookup(case_ids=linked)
                map_partial = map_partial or incomplete
                map_enterprises = map_enterprises({r.enterprise_id for r in observed})
            else:
                map_enterprises = frozenset()
        lookup_ids = map_enterprises if map_enterprises is not None else source_ids
        if map_enterprises is not None and not map_enterprises:
            registrations, registry_partial = (), False
        elif lookup_ids is not None and self.registry_lookup is not None:
            registrations, registry_partial = self.registry_lookup(enterprise_ids=lookup_ids,
                case_ids={link['candidate_id'] for link in links if link['status']=='confirmed'})
        else:
            page, registry_partial = self.registry()
            page = tuple(page)
            registry_partial = registry_partial or len(page)>REGISTRY_OBSERVATION_CAP
            registrations = page[:REGISTRY_OBSERVATION_CAP]
            if self.registry_lookup is not None:
                case_ids = {link['candidate_id'] for link in links if link['status']=='confirmed'}
                case_ids.difference_update(row.case_id for row in registrations)
                if case_ids:
                    relevant, _ = self.registry_lookup(enterprise_ids=(), case_ids=case_ids)
                    registrations = (*registrations, *relevant)
        regs = {r.case_id:r for r in registrations
                if valid_uen(r.uen) and r.uen == r.uen.upper() and r.observed_at <= now < r.expires_at}
        by_enterprise = defaultdict(list)
        for reg in regs.values():
            by_enterprise[reg.enterprise_id].append(reg)
        supporting_places = defaultdict(set)
        modern_relations = defaultdict(list)
        for record in links:
            reg, place = regs.get(record['candidate_id']), maps.get(record['place_id'])
            if reg and place and _relationship_support(record,reg,place,now):
                supporting_places[place.id].add(reg.enterprise_id)
                if record.get('map_policy'):
                    modern_relations[place.id].append(record.get('revision',''))
        rows, trusted, claimed = [], {}, set()
        registry_suggestions = []
        map_incomplete = map_unavailable or map_partial or len(locations)>PLACE_OBSERVATION_CAP
        coincident = _coincident_places(maps.values()) if not map_incomplete and render_registry else {}
        display_aliases = set()
        for identity, observations in by_enterprise.items():
            if lookup_ids is not None and identity not in lookup_ids:
                continue
            observations.sort(key=lambda row:(row.observed_at,row.case_id), reverse=True)
            reg = observations[0]
            if reg.status == 'pending' and reg.registration_fingerprint:
                reviewed = next((row for row in observations[1:] if row.status != 'pending'), None)
                if (reviewed is not None and reviewed.status == 'evidence_usable'
                        and reviewed.synthetic == reg.synthetic
                        and reviewed.registration_fingerprint == reg.registration_fingerprint):
                    reg = reviewed
            registry_view = reg.view() if maps else None
            suggestions = [x for place in maps.values() if (x:=_visible_match(registry_view,place)) is not None]
            suggestions.sort(key=lambda x:(x['level']=='conflict',-x['scores']['candidate'],x['place_id']))
            if (place := maps.get(map_detail)) is not None and place.synthetic==reg.synthetic:
                if suggestion := next((x for x in suggestions if x['place_id']==map_detail),None):
                    registry_suggestions.append((suggestion['scores']['candidate'],dict(candidate_id=reg.case_id,
                        name=reg.name,level=suggestion['level'],can_review=reviewable_osm_pair(reg,place,now))))
            if len(suggestions) > 20:
                map_partial = True
            incompatible = {x['place_id'] for x in suggestions if x['level']=='conflict'}
            conflicting_links = any(identity in owners and (len(owners)!=1 or place_id in incompatible)
                                     for place_id,owners in supporting_places.items())
            conflict = conflicting_links or len({_name_parts(x.name,'SG')[0] for x in observations}) > 1
            own_places = [maps[p] for p, owners in supporting_places.items()
                          if owners=={identity} and p not in incompatible]
            if conflict:
                own_places = []
            claimed.update(p.id for p in own_places)
            has_suggestion = any(x['level']!='conflict' for x in suggestions)
            status = ('conflict' if conflict or (suggestions and not has_suggestion) else 'consistent' if own_places
                      else 'pending_match' if has_suggestion else 'single_source')
            if render_registry:
                map_scope = None
                if scoring_history and not map_incomplete:
                    # Visible suggestions can affect the score before an association is confirmed.
                    relevant = {item['place_id'] for item in suggestions} | {p.id for p in own_places}
                    map_scope = [(key,maps[key].source_version,(maps[key].persistence or {}).get('policy_hash'),
                                  sorted(maps[key].permitted_destinations)) for key in sorted(relevant)]
                row = self._registry_row(reg,observations,own_places,suggestions[:20],status,now,map_scope=map_scope)
                if not registry_partial and len(links)<1000:
                    for place in own_places:
                        peer = coincident.get(place.id)
                        if peer and peer.id not in supporting_places and peer.id not in incompatible:
                            display_aliases.add(peer.id)
                            row['source_observations'].append(dict(_place_ref(peer),coincident_unreviewed=True))
                rows.append(row)
            business_places = [place.id for place in own_places if place.provider=='overture' or (
                modern_relations[place.id] and 'map_api:business_evidence' in place.permitted_destinations)]
            address_observed = any(modern_relations[place.id] and place.fields.get('address', '').strip()
                                   for place in own_places)
            address_attribution_pending = not address_observed and status != 'conflict' and any(
                item['level'] != 'conflict'
                and maps[item['place_id']].fields.get('address', '').strip()
                and not supporting_places.get(item['place_id'], set()) - {identity}
                for item in suggestions)
            trusted[identity] = dict(enterprise_id=identity,country_code='SG',uen=reg.uen,name=reg.name,
                dataset_ids=sorted({x.dataset_id for x in observations if x.dataset_id}),
                source_revision=fingerprint(dict(registry=[(x.case_id,x.revision,x.rights_revision,x.review_revision,x.status,x.expires_at.isoformat())
                    for x in observations], locations=sorted((p.id,p.source_version,(p.persistence or {}).get('policy_hash'),
                        sorted(modern_relations[p.id])) for p in own_places),commercial=sorted(business_places),
                    rules=self.rules.revision)),
                identity_confirmed=reg.status=='evidence_usable',identity_conflict=status=='conflict',
                address_observed_for_review=address_observed,
                address_attribution_pending=address_attribution_pending,
                commercial_relevance=bool(business_places and any(code in INDUSTRIES for code in reg.industries)),
                automatic_commercial_relevance=any(modern_relations[place_id] and
                    any(category in self.rules.map_category_priority for category in maps[place_id].industries)
                    for place_id in business_places),
                synthetic=any(x.synthetic for x in observations) or any(p.synthetic for p in own_places))
            if (include_admission_website and source_ids is not None and status != 'conflict'
                    and reg.status == 'evidence_usable' and not reg.synthetic):
                website_fields = self.admission_website(identity, reg.name)
                if 0 < len(website_fields) <= 30:
                    trusted[identity]['qualification_fields'] = list(website_fields)
        if source_ids is not None:
            return rows,trusted,registry_partial or map_incomplete,None
        independent_ids = set(maps)-claimed-display_aliases if map_enterprises is None else set()
        if map_detail in display_aliases:
            independent_ids.add(map_detail)
        for place in maps.values():
            if place.id not in independent_ids:
                continue
            overlapping = coincident.get(place.id)
            if overlapping and overlapping.id not in independent_ids:
                overlapping = None
            if overlapping and (overlapping.id==map_detail or place.provider=='overture' and place.id!=map_detail):
                continue
            row = self._map_row(place,now)
            if overlapping:
                row['source_observations'].append(_place_ref(overlapping))
            rows.append(row)
        if map_detail in maps and map_detail not in claimed:
            detail=next(row for row in rows if row['id']==map_detail)
            registry_suggestions.sort(key=lambda entry:(entry[1]['level']=='conflict',-entry[0],entry[1]['candidate_id']))
            detail['registry_suggestions']=[value for _,value in registry_suggestions[:20]]
        partial = registry_partial or (map_incomplete if scoring_history else map_partial or map_incomplete)
        providers = dict(registry='available' if regs else 'no_current_observations',
                         map='unavailable' if map_unavailable else 'available' if maps else 'no_current_authorized_places',
                         website='available' if any(row['website'] for row in rows) else 'no_current_verified_site')
        return rows,trusted,partial,providers

    def _registry_row(self, reg, observations, places, suggestions, status, now, *, map_scope=None):
        sites = [_location(p,reviewed=True) for p in places]
        obs = [dict(provider='sg_acra',id=r.case_id,version=r.revision,attribution=REGISTRY_ATTRIBUTION,
                    dataset_id=r.dataset_id,observed_at=r.observed_at.isoformat(),expires_at=r.expires_at.isoformat(),status=r.status)
               for r in observations]
        web = ()
        if reg.status == 'evidence_usable' and not reg.synthetic:
            # An isolated registry case has a stable enterprise ID before legacy lead admission.
            web = tuple(item for item in self.website(reg.enterprise_id) if item.expires_at > now)
            if not web and reg.legacy_lead_id and reg.legacy_lead_id != reg.enterprise_id:
                web = tuple(item for item in self.website(reg.legacy_lead_id) if item.expires_at > now)
        website = next((item.field_value for item in web if item.field_name=='website'),None)
        for item in web:
            obs.append(dict(provider='official_website',id=item.evidence_id,version=None,attribution='企业官方网站',
                            observed_at=item.observed_at.isoformat(),expires_at=item.expires_at.isoformat(),source_url=item.source_url,
                            field=item.field_name,value=item.field_value))
        industries = list(dict.fromkeys(reg.industries))
        profiles = [INDUSTRIES[code] for code in industries if code in INDUSTRIES]
        priorities = [self.rules.industry_priority.get(code, INDUSTRIES[code][1]) for code in industries if code in INDUSTRIES]
        products = list(dict.fromkeys(product for profile in profiles for product in profile[2]))
        def score(evidence):
            return assess(self.rules,priority=min(priorities,default=None),official=True,
                industry_observed=bool(industries),observed_at=reg.observed_at,now=now,
                location=next((p['precision'] for p in sites if p['longitude'] is not None),None),consistent=status=='consistent',
                conflict=status=='conflict',website=any(item.field_name=='website' for item in evidence),
                products=any(item.field_name=='products' and supports_application(item.field_value,self.rules) for item in evidence),
                operations=any(item.field_name=='factory_evidence' for item in evidence),
                commercial_location=not places or all(p.provider=='overture' or 'map_api:business_evidence' in p.permitted_destinations
                    for p in places))

        value, confidence = score(web)
        result = dict(id=reg.enterprise_id,enterprise_id=reg.enterprise_id,candidate_id=reg.case_id,lead_id=reg.legacy_lead_id,
            name=reg.name,country_code='SG',region=next((p['region'] for p in sites if p['region']),None),
            industries=industries,products=products,status=status,review_status=reg.status,locations=sites,value=value,
            confidence=confidence,source_observations=obs+[_place_ref(p) for p in places],matches=suggestions,
            website=website,needs_review=status!='consistent' or confidence['score']<self.rules.review_threshold,
            synthetic=reg.synthetic,can_admit=self.admission_available(reg.enterprise_id))
        if map_scope is not None and all(r.rights_revision and not r.synthetic for r in observations) and not any(p.synthetic for p in places):
            # Persist a separately computed baseline when the current view contains
            # formal website evidence whose rights only permit a live projection.
            retained_web = tuple(item for item in web if not item.transient_only)
            history_value, history_confidence = score(retained_web) if retained_web != web else (value, confidence)
            registry = [(r.case_id,r.revision,r.rights_revision,r.review_revision,r.expires_at.isoformat()) for r in observations]
            site_evidence = sorted((item.evidence_id,item.permission_id,item.expires_at.isoformat()) for item in retained_web)
            source_scope = fingerprint(dict(registry=registry,map=map_scope,site=site_evidence,
                                            places=sorted(p.id for p in places),status=status))
            expires_at = min(item.expires_at for item in (*observations,*retained_web))
            result['_score_snapshot'] = dict(enterprise_id=reg.enterprise_id,source_scope=source_scope,
                expires_at=expires_at.astimezone(timezone.utc).isoformat(),scores=dict(value=history_value,confidence=history_confidence),
                needs_review=status!='consistent' or history_confidence['score']<self.rules.review_threshold)
        return result

    def _map_row(self, place, now):
        site = _location(place)
        priority = min((self.rules.map_category_priority[x] for x in place.industries
                        if x in self.rules.map_category_priority),default=None)
        value, confidence = assess(self.rules,priority=priority if place.provider=='overture' else None,
            official=False,industry_observed=bool(place.industries),
            observed_at=None,now=now,location=site['precision'] if site['longitude'] is not None else None,
            consistent=False,conflict=False,commercial_location=place.provider=='overture')
        return dict(id=place.id,enterprise_id=None,candidate_id=None,lead_id=None,name=site['name'],country_code='SG',
            region=site['region'],industries=place.industries,products=[],status='unconfirmed',review_status=place.review_status,
            locations=[site],value=value,confidence=confidence,source_observations=[_place_ref(place)],matches=[],
            website=None,needs_review=True,synthetic=place.synthetic,can_admit=False)

    @staticmethod
    def _matches(row, query):
        if query.text and query.text.casefold() not in row['name'].casefold():
            return False
        if query.status and row['status']!=query.status or query.industry and query.industry not in row['industries']:
            return False
        if query.min_value is not None and row['value']['score'] < query.min_value:
            return False
        if query.region is None and query.location_precision is None and query.bbox is None:
            return True
        def accepts(place):
            if query.region and place['region']!=query.region or query.location_precision and place['precision']!=query.location_precision:
                return False
            if query.bbox is None:
                return True
            west,south,east,north=query.bbox
            lon,lat=place['longitude'],place['latitude']
            return lon is not None and west<=lon<=east and south<=lat<=north
        return any(accepts(place) for place in row['locations']) or (
            not row['locations'] and query.location_precision=='unknown' and not query.region and not query.bbox)

    def query(self, query: FusionQuery, *, map_enterprises=None):
        rows,_,partial,providers=self._read(map_enterprises=map_enterprises)
        rows = sorted((row for row in rows if self._matches(row,query)),
            key=lambda row:(bool(row['enterprise_id'])==(query.mode=='map_first'),-row['value']['score'],row['name'].casefold(),row['id']))
        end=query.offset+query.limit
        return dict(items=rows[query.offset:end],total=None if partial else len(rows),partial=partial,
            next_offset=end if end<len(rows) else None,providers=providers,ruleset=self.rules.revision)

    def detail(self, identity):
        rows,_,_,_=self._read(detail_id=identity)
        result=next((row for row in rows if row['id']==identity),None)
        if result is None:
            raise LeadError('not_found')
        return result

    def scoring_batch(self):
        rows,_,partial,_ = self._read(scoring_history=True)
        snapshots = [row['_score_snapshot'] for row in rows if '_score_snapshot' in row]
        return snapshots,len(rows)-len(snapshots),partial

    def scoring_source(self, identity):
        rows,_,partial,_ = self._read(detail_id=identity,scoring_history=True)
        if partial:
            return None
        return next((row.get('_score_snapshot') for row in rows if row['id']==identity),None)

    def source(self, enterprise_id):
        """Trusted server projection for formal admission; never a public query."""
        return self.sources((enterprise_id,)).get(enterprise_id)

    def identity_source(self, enterprise_id):
        """Resolve the current identity without depending on website supplementation."""
        _, trusted, _, _ = self._read(source_ids={enterprise_id}, include_admission_website=False)
        evidence = trusted.get(enterprise_id)
        if not evidence or evidence['identity_conflict'] or not evidence['identity_confirmed']:
            return evidence
        name = normalize_match_text(evidence['name'])
        registrations, partial = (self.registry_lookup(legal_name=evidence['name'])
                                   if self.registry_lookup is not None else self.registry())
        now = self.clock()
        identities = {row.enterprise_id for row in registrations if not row.synthetic and valid_uen(row.uen)
                      and row.uen == row.uen.upper() and row.observed_at <= now < row.expires_at
                      and normalize_match_text(row.name) == name}
        if partial or identities != {enterprise_id}:
            return dict(evidence, identity_conflict=True)
        return evidence

    def sources(self, enterprise_ids):
        identities = frozenset(enterprise_ids)
        if not identities:
            return {}
        _,trusted,_,_=self._read(source_ids=identities)
        return trusted

    def admission_cohort(self, limit):
        """Resolve current enterprise evidence for already reviewed place relationships."""
        if self.registry_lookup is None:
            raise LeadError('scope_not_configured')
        links = tuple(self.relationships())
        # RelationshipService.list is capped. A capped snapshot cannot rule out other associations.
        if len(links) >= 1000:
            raise LeadError('resource_limit')
        cases = {link['candidate_id'] for link in links if link['status']=='confirmed'}
        if not cases:
            return {}
        if len(cases) > limit:
            raise LeadError('resource_limit')
        registrations, partial = self.registry_lookup(case_ids=cases)
        if partial:
            raise LeadError('database_unavailable')
        identities = {row.enterprise_id for row in registrations}
        if not identities:
            return {}
        _, trusted, partial, _ = self._read(source_ids=identities, relationship_snapshot=links)
        if partial:
            raise LeadError('database_unavailable')
        return {identity: trusted.get(identity) for identity in identities}
