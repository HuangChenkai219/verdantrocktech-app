"""Reusable enrichment orchestration; CLI and future services share this layer."""
import csv
import json
import re
from hashlib import sha256
from pathlib import Path
from time import monotonic
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import Company,CompanyVerification,SourceRecord,BusinessLocation,utcnow
from ..quality import license_status
from ..cleaning import normalize_match_text, website_domain
from .config import EnrichmentConfig
from .discovery import ExistingWebsiteDiscovery
from .models import WebsitePermission,EnrichmentRun,FieldEvidence,FieldAction,Proposal
from .evidence import EvidenceManager
from .extractor import parse_page
from .offline_html import OfflineResult, Observation, parse_offline_html
from .attribution import RULESET as ATTRIBUTION_RULESET, attribute_page
from .contacts import valid_email
from .resolver import assess_identity
from .industry import assess_business
from .http import validate_url,SafeWebsiteClient,WebError
from .fusion import WebsiteCollectionScope


def _corroborated_names(parsed: OfflineResult, company: Company) -> list[Observation]:
    """Associate extra name claims with the existing company, for human review only."""
    expected = normalize_match_text(company.company_name)
    if parsed.status != 'parsed' or not expected:
        return []
    countries = {}
    names = {}
    for observation in parsed.observations:
        if observation.method != 'jsonld':
            continue
        if observation.field == 'country_code':
            countries[observation.locator.removesuffix('/address/addressCountry')] = observation.value
        elif observation.field in {'company_name', 'legal_name'}:
            node = observation.locator.rsplit('/', 1)[0]
            if node not in names or observation.field == 'legal_name':
                names[node] = observation
    return [observation for node, observation in names.items()
            if countries.get(node) == company.country_code
            and normalize_match_text(observation.value) == expected]


class EnrichmentService:
    def __init__(self,session: Session,config: EnrichmentConfig | None=None,*,industry_config=None,owner_website_source=None):
        self.session=session;self.config=config or EnrichmentConfig();self.evidence=EvidenceManager(session)
        self.industry_config=industry_config
        self.owner_website_source = owner_website_source

    def company(self,company_id: str) -> Company:
        c=self.session.get(Company,company_id)
        if not c:raise ValueError('company_not_found')
        sources=self.session.scalars(select(SourceRecord).where(SourceRecord.company_id==company_id)).all()
        if (self.owner_website_source and not sources and self.session.scalar(select(WebsitePermission.id).where(
                WebsitePermission.company_id == company_id, WebsitePermission.discovery_provider == 'manual',
                WebsitePermission.rights_basis == self.owner_website_source))):
            return c
        from ..b2b_sources.acra.service import approved_link,registration_link
        registration=registration_link(self.session,company_id)
        if registration:
            if not approved_link(self.session,company_id):raise ValueError('independent_company_license_required')
            if not sources:return c
        if not sources or any(s.source_provider!='overture' or license_status(s)!='known_overture_places' for s in sources):
            raise ValueError('independent_company_license_required')
        return c

    def list_companies(self) -> list[dict]:
        result=[]
        from ..b2b_sources.acra.service import registration_link
        for c in self.session.scalars(select(Company).order_by(Company.internal_id)):
            try:self.company(c.internal_id)
            except ValueError:continue
            registry=registration_link(self.session,c.internal_id)
            result.append({'company_id':c.internal_id,'company_name':c.company_name,'country_code':c.country_code,
                'region':c.region,'website':c.website,'discovery_status':'candidate_website' if c.website else 'awaiting_discovery',
                'scope':'acra_legal_entity' if registry else 'central_overture',
                'license_status':'licensed_acra_registration' if registry else 'known_overture_places'})
        return result

    def detail(self,company_id: str) -> dict:
        c=self.company(company_id)
        fields={f:getattr(c,f) for f in ('company_name','country_code','region','city','website','phone','email','industry_category')}
        v=self.session.get(CompanyVerification,company_id)
        return {'company_id':company_id,**fields,'locations':[{'location_id':l.id,'address':l.address,'city':l.city,'region':l.region,
                'latitude':l.latitude,'longitude':l.longitude} for l in c.locations],
                'canonical_field_evidence':self.evidence.facts(company_id),
                'human_verification':{k:getattr(v,k) if v else 'unknown' for k in ('industry_relevance','existence','contact','purchase_need')},
                'websites':[{'website_id':w.id,'url':w.website_url,'identity_status':w.identity_status,
                    'access_status':w.access_status,'storage_status':w.storage_status,'rights_basis':w.rights_basis,
                    'terms_url':w.terms_url,'actor':w.actor} for w in self.session.scalars(select(WebsitePermission).where(WebsitePermission.company_id==company_id))],
                'runs':[{'run_id':r.id,'status':r.status,'metrics':json.loads(r.metrics_json)} for r in self.session.scalars(select(EnrichmentRun).where(EnrichmentRun.company_id==company_id).order_by(EnrichmentRun.started_at))]}

    def add_website(self,company_id: str,url: str,provider: str,actor: str,reason: str,*,confirmed: bool=False) -> WebsitePermission:
        self.company(company_id);url=validate_url(url)
        if provider not in {'manual','overture','licensed_discovery','company_registry'}:raise ValueError('website_source_denied')
        if not actor.strip() or not reason.strip() or len(actor)>120 or len(reason)>1000:raise ValueError('actor_and_reason_required')
        existing=self.session.scalar(select(WebsitePermission).where(WebsitePermission.company_id==company_id,WebsitePermission.website_url==url))
        if existing:
            if confirmed and existing.identity_status!='human_confirmed':raise ValueError('use_verify_website_for_existing_candidate')
            return existing
        w=WebsitePermission(company_id=company_id,website_url=url,discovery_provider=provider,
            identity_status='human_confirmed' if confirmed else 'pending',actor=actor,rights_basis=reason)
        self.session.add(w);self.session.flush();return w

    def verify_website(self,website_id: str,actor: str,reason: str,*,confirmed: bool=True) -> WebsitePermission:
        w=self.session.get(WebsitePermission,website_id)
        if not w:raise ValueError('website_not_found')
        self.company(w.company_id)
        if not actor.strip() or not reason.strip():raise ValueError('actor_and_reason_required')
        # Additive authorization history; do not silently mutate prior attestations.
        self._website_event(w,'verify_website',actor,reason,{'identity_status':'human_confirmed' if confirmed else 'rejected'})
        return w

    def _website_event(self,w,action,actor,reason,changes):
        from .models import WebsiteAction
        if len(actor)>120 or len(reason)>1000:raise ValueError('actor_or_reason_too_long')
        before={k:getattr(w,k) for k in changes}
        self.session.add(WebsiteAction(website_id=w.id,action=action,actor=actor,reason=reason,
            before_json=json.dumps(before),after_json=json.dumps(changes)))
        for k,v in changes.items():setattr(w,k,v)
        self.session.flush()

    def permit(self,website_id: str,actor: str,basis: str,terms_url: str,*,access: str='permitted',storage: str='permitted') -> WebsitePermission:
        w=self.session.get(WebsitePermission,website_id)
        if not w:raise ValueError('website_not_found')
        self.company(w.company_id);validate_url(terms_url)
        if access not in {'permitted','denied','unknown'} or storage not in {'permitted','denied','unknown'}:raise ValueError('invalid_rights_status')
        if not actor.strip() or not basis.strip():raise ValueError('rights_basis_and_actor_required')
        self._website_event(w,'rights_review',actor,basis,{'access_status':access,'storage_status':storage,
            'rights_basis':basis,'terms_url':terms_url,'actor':actor})
        return w

    def discover(self,company_id: str) -> None:
        c=self.company(company_id)
        for candidate in ExistingWebsiteDiscovery().discover(c):
            self.add_website(company_id,candidate.url,candidate.provider,'system','Existing permissive Overture website field; identity and website reuse rights unknown')

    def backfill_existing(self,company_id) -> int:
        """Link existing source fields without refreshing their age or upgrading their truth status.

        Only unmodified single-source Overture companies qualify. If manual or field
        edits exist, an operator must establish provenance instead of guessing it.
        """
        from .models import CompanyFact
        from ..models import ReviewAction,ReviewItem
        c=self.company(company_id)
        sources=self.session.scalars(select(SourceRecord).where(SourceRecord.company_id==company_id)).all()
        if len(sources)!=1:return 0
        if self.session.scalar(select(FieldAction.id).join(FieldEvidence).where(FieldEvidence.company_id==company_id)):return 0
        if self.session.scalar(select(ReviewAction.id).join(ReviewItem).where(ReviewItem.source_record_id==sources[0].source_record_id)):return 0
        source=sources[0];url=source.source_url or 'https://docs.overturemaps.org/guides/places/'
        count=0
        targets=[(None,c,('company_name','country_code','region','city','website','phone','email'))]
        targets.extend((loc.id,loc,('address','region','city')) for loc in c.locations if loc.id==source.location_id)
        for scope,target,fields in targets:
            for name in fields:
                value=getattr(target,name)
                if not value:continue
                if self.session.scalar(select(CompanyFact.id).where(CompanyFact.company_id==company_id,
                    CompanyFact.scope== (scope or 'company'),CompanyFact.field_name==name)):continue
                if name=='website':
                    # Preserve old HTTP field exactly; no automatic HTTPS verification or update.
                    from .discovery import ExistingWebsiteDiscovery
                    candidates=ExistingWebsiteDiscovery().discover(c)
                    if not candidates:continue
                p=Proposal(company_id=company_id,business_location_id=scope,field_name=name,field_value=value,
                    source_provider='overture',source_url=url,observed_at=source.extracted_at,license_status='permitted',
                    rights_basis=f'{source.source_license}; retained source metadata applies',confidence=0.6,
                    notes=f'Legacy source observation, not newly verified; record={source.source_record_id}; version={source.source_version}; original_value={getattr(target,name)}')
                e=self.evidence.propose(p);e.verification_status='source_observed'
                self.session.add(CompanyFact(company_id=company_id,scope=scope or 'company',field_name=name,
                    field_value=getattr(target,name),evidence_id=e.evidence_id));self.session.flush();count+=1
        return count

    def verify_company(self,company_id: str,dimension: str,value: str,actor: str,reason: str,evidence_url: str):
        """Explicit human decisions reuse existing review audit; dimensions stay independent."""
        from ..models import ReviewItem
        from ..review import apply_action
        from .evidence import validate_source_url
        self.company(company_id);validate_source_url(evidence_url)
        source=self.session.scalar(select(SourceRecord).where(SourceRecord.company_id==company_id))
        if source:
            source_provider,source_record_id=source.source_provider,source.source_record_id
        else:
            from ..b2b_sources.acra.service import approved_link
            registration=approved_link(self.session,company_id)
            source_provider,source_record_id='sg_acra',registration.uen
        item=self.session.scalar(select(ReviewItem).where(ReviewItem.source_provider==source_provider,
            ReviewItem.source_record_id==source_record_id,ReviewItem.reason=='enrichment_company_verification'))
        if not item:
            item=ReviewItem(source_provider=source_provider,source_record_id=source_record_id,
                candidate_company_id=company_id,reason='enrichment_company_verification',evidence_json='{}')
            self.session.add(item);self.session.flush()
        return apply_action(self.session,item.id,'verify',actor,reason,dimension=dimension,value=value,evidence_url=evidence_url)

    def run(self,company_id: str,*,wire=None,probe_only: bool=False,website_id: str | None=None,
            execution_id: str | None=None, approved_pages: tuple[str, ...] | None=None,
            collection_scope: WebsiteCollectionScope | None=None,
            technical_fields: frozenset[str] | None=None) -> dict:
        c=self.company(company_id)
        if approved_pages is not None and not (self.owner_website_source and execution_id and website_id):
            raise ValueError('worker_website_scope_required')
        if technical_fields is not None and (not technical_fields or approved_pages is None or collection_scope is not None
                or not technical_fields <= {'website', 'company_name', 'products', 'description', 'business_role'}):
            raise ValueError('worker_website_scope_required')
        if collection_scope is not None:
            collection_scope = WebsiteCollectionScope.model_validate_json(collection_scope.model_dump_json())
            if (not execution_id or not website_id or wire is None or probe_only or approved_pages is not None
                    or len(collection_scope.pages) > self.config.max_pages
                    or len(collection_scope.request_urls) > self.config.max_requests):
                raise ValueError('worker_website_scope_required')
            scoped_site = self.session.get(WebsitePermission, website_id)
            collection_scope.check(c, scoped_site, utcnow())
            dispatch = wire

            def scoped_wire(url):
                if url not in collection_scope.request_urls:
                    raise WebError('website_collection_scope_denied')
                collection_scope.check(c, scoped_site, utcnow())
                return dispatch(url)

            approved_pages = collection_scope.pages[1:]
            wire = scoped_wire
        if execution_id is None:
            self.discover(company_id)
        elif website_id is None or probe_only:
            raise ValueError('worker_website_scope_required')
        run=EnrichmentRun(id=execution_id,company_id=company_id,status='running');self.session.add(run);self.session.flush()
        began=monotonic();client=SafeWebsiteClient(self.config,wire=wire)
        metrics={'run_id':run.id,'company_id':company_id,'status':'awaiting_discovery','pages':0,'requests':0,
            'website_found':False,'website_confirmed':False,'website_accessed':False,'profile_extracted':False,
            'phone_count':0,'email_count':0,'field_count':0,'conflicts':0,'identity_verified':False,
            'industry_verified':False,'human_review_required':True,'business_value':'unknown','html_parsing':[]}
        query=select(WebsitePermission).where(WebsitePermission.company_id==company_id)
        if website_id:query=query.where(WebsitePermission.id==website_id)
        websites=self.session.scalars(query.order_by(WebsitePermission.created_at.desc())).all()
        w=websites[0] if websites else None
        if w:
            metrics['website_found']=True;metrics['website_confirmed']=w.identity_status=='human_confirmed'
            if probe_only:
                # robots metadata is a separate, bounded probe; no company page facts extracted.
                try:metrics.update(client.probe(w.website_url),status='robots_probe_only')
                except WebError as e:metrics['status']=str(e)
                except KeyboardInterrupt:metrics['status']='cancelled'
            elif w.access_status!='permitted' or w.storage_status!='permitted':
                metrics['status']='permission_denied' if 'denied' in (w.access_status,w.storage_status) else 'permission_unknown'
            elif w.identity_status=='rejected':metrics['status']='website_identity_rejected'
            else:
                try:
                    body, charset = client.page_content(w.website_url)
                    home = parse_page(w.website_url, body.decode('utf-8', errors='replace'))
                    pages = [home]
                    content = [(body, charset)]
                    # Only the home page's selected semantic links; no recursive traversal.
                    selected = (approved_pages if approved_pages is not None else
                                sorted(home.links,key=lambda u:('contact' not in u.lower(),u)))[:self.config.max_pages-1]
                    for url in selected:
                        if url==w.website_url:continue
                        try:
                            body, charset = client.page_content(url)
                            pages.append(parse_page(url, body.decode('utf-8', errors='replace')))
                            content.append((body, charset))
                        except WebError as e:
                            metrics.setdefault('page_errors',[]).append(str(e))
                            if str(e) in {'access_control_blocked','server_failed','network_timeout','network_failed','request_limit'}:break
                    metrics['website_accessed']=True
                    identity=assess_identity(c.company_name,c.country_code,pages,
                        address=c.locations[0].address if len(c.locations)==1 else None,phone=c.phone)
                    metrics['identity']=identity
                    if w.identity_status!='human_confirmed':w.identity_status=identity['status']
                    if identity['status']=='country_conflict':metrics['status']='identity_country_conflict'
                    elif w.identity_status not in {'human_confirmed','machine_supported'}:metrics['status']='website_identity_needs_review'
                    else:
                        if collection_scope is not None:
                            collection_scope.check(c, w, utcnow())
                        metrics['status']='extracted_pending_review';metrics['profile_extracted']=True
                        field_scope = (frozenset(collection_scope.permission.grant.fields)
                                       if collection_scope is not None else technical_fields)
                        self._extract(c,w,pages,content,metrics,fields=field_scope)
                except WebError as e:metrics['status']=str(e)
                except KeyboardInterrupt:metrics['status']='cancelled'
        metrics.update(requests=client.requests,pages=client.pages,decoded_bytes=client.bytes,duration_seconds=round(monotonic()-began,3))
        run.status=metrics['status'];run.ended_at=utcnow();run.metrics_json=json.dumps(metrics)
        self.session.flush();return metrics

    def _extract(self,c,w,pages,content,metrics,*,fields=None):
        contacts={field:{} for field in ('phone','email')}
        page_roles = []
        manufacturer_text = []
        publisher_operates = False
        host = website_domain(w.website_url)
        proposals=[]
        def add(field,value,url,confidence=0.85,*,observation=None):
            if (fields is not None and field not in fields) or not isinstance(value,str) or not value.strip():return
            if field == 'products' and re.search(r'@|https?://|\+\d[\d .()-]{6,}\d', value, re.I):
                return
            try:
                p=Proposal(company_id=c.internal_id,field_name=field,field_value=value[:1000],source_provider='official_website',
                    source_url=url,license_status='permitted',rights_basis=w.rights_basis,permission_id=w.id,
                    confidence=confidence,notes=observation.proposal_notes() if observation else
                    'Published website claim; not proof of contact delivery, legal registration or facility ownership')
                proposals.append(self.evidence.propose(p))
            except ValueError:
                # One malformed structured field cannot discard the other page evidence.
                metrics.setdefault('invalid_fields',[]).append(field)
        if not self.owner_website_source:
            add('website',w.website_url,w.website_url,0.95 if w.identity_status=='human_confirmed' else 0.9)

        def observe(field, value, claim):
            return Observation(field, value, claim.source_url, claim.page_id, claim.content_sha256,
                               claim.method, claim.locator, ATTRIBUTION_RULESET)

        for index, (page, (body, encoding)) in enumerate(zip(pages, content, strict=True), 1):
            page_id = f'page-{index}'
            parsed = parse_offline_html(page.url, body, country=c.country_code, page_id=page_id, encoding=encoding)
            page_summary = {
                'page_id': page_id, 'status': parsed.status if parsed.status in {'parsed', 'partial'} else 'legacy_fallback',
                'issues': list(parsed.issues), 'encoding': parsed.encoding,
                'content_sha256': (parsed.observations[0].content_sha256 if parsed.observations else sha256(body).hexdigest()),
            }
            metrics['html_parsing'].append(page_summary)
            # ASCII has identical byte interpretation under the legacy decode. Keep the
            # original diagnostic, but do not infer subjects from lossy non-ASCII fallback.
            if parsed.status == 'rejected' and body.isascii() and 'encoding_not_supported' in parsed.issues:
                parsed = parse_offline_html(page.url, body, country=c.country_code, page_id=page_id)
            attributions = attribute_page(parsed, c.company_name, c.country_code)
            owned = [claim for claim in attributions.claims
                     if claim.status == 'observed' and claim.subject == c.company_name]
            page_summary['attribution'] = {
                'publisher_claims': len(owned),
                'other_or_unknown_claims': len(attributions.claims) - len(owned),
                'possible_duplicate_facilities': len(attributions.possible_duplicates),
                'mixed_subjects': attributions.mixed_subjects,
            }
            if self.owner_website_source and fields is None:
                page_summary['url'] = page.url
                page_summary['observed_methods'] = sorted({item.method for item in parsed.observations})
                page_summary['public_descriptions'] = [
                    dict(value=item.value, evidence=json.loads(item.proposal_notes()))
                    for item in parsed.observations
                    if item.field == 'description' and not attributions.mixed_subjects]
            if self.owner_website_source:
                if page.url == w.website_url:
                    observation = Observation('website', page.url, page.url, page_id, page_summary['content_sha256'],
                                              'authorized_response_url', 'GET response URL')
                    add('website', page.url, page.url, 0.95, observation=observation)
                for item in parsed.observations:
                    if (item.field == 'company_name' and item.method == 'html_meta'
                            and normalize_match_text(item.value) == normalize_match_text(c.company_name)):
                        add('company_name', item.value, page.url, observation=item)
                if fields is not None and 'description' in fields and not attributions.mixed_subjects:
                    metrics.setdefault('technical_observations', []).extend(
                        dict(field='description', source=page.url, value_sha256=sha256(item.value.encode()).hexdigest(),
                             method=item.method, content_sha256=item.content_sha256)
                        for item in parsed.observations if item.field == 'description' and item.value.strip())
            corroborated_names = _corroborated_names(parsed, c)
            for observation in corroborated_names:
                add('company_name', observation.value, page.url, observation=observation)
            organizations = {item.locator.rsplit('/', 1)[0] for item in corroborated_names}
            names = {item.locator.rsplit('/', 1)[0] for item in parsed.observations
                     if item.method == 'jsonld' and item.field in {'legal_name', 'company_name'}
                     and normalize_match_text(item.value) == normalize_match_text(c.company_name)}
            if any(item.field == 'country_code' and item.value != c.country_code and
                   item.locator.removesuffix('/address/addressCountry') in names for item in parsed.observations):
                organizations.clear()
            role_claims = [claim for claim in owned if claim.relation == 'role']
            page_roles.extend(role_claims)
            products = [claim for claim in owned if claim.relation in {'manufactures', 'distributes', 'supplies'}]
            # Keep the legacy single-publisher catalogue display only if the owned text
            # explicitly describes a product and the page offers no competing subjects.
            catalogue = [p.observation for p in parsed.products if not p.has_actor_reference
                         and products and not attributions.mixed_subjects and fields is not None]
            for item in catalogue:
                add('products', item.value, page.url, observation=item)
            for claim in products:
                industry = assess_business(claim.object, self.industry_config)
                categories = industry['product_candidates']
                if claim.relation == 'manufactures':
                    manufacturer_text.append(f'We manufacture {claim.object}.')
                    if len(categories) == 1:
                        field = 'industry_category'
                        add(field, categories[0], page.url, observation=observe(field, categories[0], claim))
                if not catalogue or claim.method != 'website_attribution':
                    value = ', '.join(categories) if categories and claim.method == 'website_attribution' else claim.object
                    add('products', value, page.url, observation=observe('products', value, claim))
            disputed_facilities = {normalize_match_text(claim.subject) for claim in attributions.claims
                                   if claim.status == 'conflict'}
            for claim in owned:
                if claim.relation in {'operates', 'owns_facility'} and normalize_match_text(claim.object) not in disputed_facilities:
                    publisher_operates = publisher_operates or claim.relation == 'operates'
                    value = 'Published first-party facility claim; facility identity requires independent review'
                    add('factory_evidence', value, page.url, observation=observe('factory_evidence', value, claim))
            if fields is None and not attributions.mixed_subjects:
                for item in parsed.observations:
                    if item.method == 'jsonld' and item.field in {'legal_name', 'company_name'} and (
                            normalize_match_text(item.value) == normalize_match_text(c.company_name)):
                        add('company_name', item.value, page.url, observation=item)

            page_contacts = {'phone': 0, 'email': 0}

            def record_contact(item):
                if page_contacts[item.field] >= 5 or item.value in contacts[item.field]:
                    return
                if item.field == 'email' and (not host or not valid_email(item.value, host)):
                    return
                if fields is not None and (item.field not in fields or
                        (item.field == 'phone' and (c.country_code != 'SG' or not re.fullmatch(r'\+656[0-9]{7}', item.value)))):
                    return
                contacts[item.field][item.value] = item.source_url
                page_contacts[item.field] += 1
                add(item.field, item.value, item.source_url, 0.9, observation=item)

            if fields is None:
                for claim in owned:
                    if claim.relation in contacts:
                        record_contact(observe(claim.relation, claim.object, claim))
            for item in parsed.observations:
                if item.field in contacts and item.method == 'jsonld':
                    organization = re.sub(r'/(?:contactPoint(?:/\d+)?/)?(?:telephone|email)$', '', item.locator)
                    if organization in organizations:
                        record_contact(item)
                elif item.method == 'jsonld' and item.field in {'country_code', 'region', 'city', 'address'}:
                    if item.locator.split('/address/', 1)[0].removesuffix('/address') not in organizations:
                        continue
                    if item.field == 'address':
                        if fields is None:
                            metrics['unassigned_address_requires_review'] = True
                    else:
                        add(item.field, item.value, page.url, observation=item)
        roles = {claim.object for claim in page_roles}
        if len(roles) == 1:
            for claim in page_roles:
                add('business_role', claim.object, claim.source_url,
                    observation=observe('business_role', claim.object, claim))
        if fields is None:
            business = assess_business(' '.join(manufacturer_text), self.industry_config)
            business['role'] = next(iter(roles)) if len(roles) == 1 else 'unknown'
            if publisher_operates:
                business['factory_status'] = 'published_claim'
            metrics['business'] = business
        metrics['phone_count']=len(contacts['phone']);metrics['email_count']=len(contacts['email'])
        unique={p.evidence_id:p for p in proposals};metrics['field_count']=len(unique)
        metrics['conflicts']=sum(p.verification_status=='conflict' for p in unique.values())
        if fields is None and self.config.auto_apply and w.identity_status=='human_confirmed':
            for e in unique.values():
                if e.field_name in {'website','phone','email'} and e.confidence>=self.config.auto_confidence_threshold and e.verification_status=='pending':
                    self.evidence.decide(e.evidence_id,'accept','system','Permitted high-confidence non-conflicting public field',automatic=True)

    def sales_rows(self) -> list[dict]:
        """One eligibility implementation for quality reports and reviewed exports."""
        rows=[]
        for item in self.list_companies():
            c=self.company(item['company_id']);v=self.session.get(CompanyVerification,c.internal_id)
            if not v or v.industry_relevance!='confirmed' or v.existence!='confirmed':continue
            if item['scope']=='acra_legal_entity':
                from ..b2b_sources.acra.service import approved_link
                registry=approved_link(self.session,c.internal_id)
                if (not registry or registry.industry_confirmation!='confirmed' or registry.sales_approval!='approved'
                    or registry.production_confirmation!='confirmed'):continue
            facts=self.evidence.facts(c.internal_id)
            for name,fact in facts.items():
                e=self.session.get(FieldEvidence,fact['evidence_id'])
                if e.license_status!='permitted' or e.verification_status!='approved':continue
                try:self.evidence._validate(Proposal(**{k:getattr(e,k) for k in Proposal.model_fields}))
                except ValueError:continue
                rows.append({'company_id':c.internal_id,'field_name':name,'field_value':fact['value'],
                    'evidence_id':e.evidence_id,'source_url':e.source_url,'observed_at':e.observed_at.isoformat(),
                    'verification_status':e.verification_status,'license_status':e.license_status})
        return rows

    def export(self,path: Path) -> int:
        from ..cli import _csv_cell
        path=Path(path)
        if path.exists():raise ValueError('output_already_exists')
        rows=self.sales_rows()
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('x',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=['company_id','field_name','field_value','evidence_id','source_url','observed_at','verification_status','license_status'])
            writer.writeheader();writer.writerows({k:_csv_cell(v) for k,v in row.items()} for row in rows)
        return len({r['company_id'] for r in rows})
