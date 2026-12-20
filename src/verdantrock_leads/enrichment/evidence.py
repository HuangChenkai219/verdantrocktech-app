"""Transactional conflict-aware updates with reversible field provenance."""
import hashlib
import json
from uuid import uuid4
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import Company, BusinessLocation, ReviewItem, utcnow
from ..cleaning import normalize_name, website_domain
from .models import Proposal, FieldEvidence, CompanyFact, FieldAction, WebsitePermission
from .http import validate_url
from urllib.parse import urlsplit,urlunsplit,parse_qs
from datetime import timezone


def validate_source_url(url: str) -> None:
    p=urlsplit(url)
    validate_url(urlunsplit((p.scheme,p.netloc,p.path,'','')))
    if p.fragment:raise ValueError('unsafe_evidence_url')
    if p.query and not (p.hostname=='explore.overturemaps.org' and set(parse_qs(p.query))=={'id'}):
        raise ValueError('unsafe_evidence_url')


class EvidenceManager:
    def __init__(self,session: Session): self.session=session

    @staticmethod
    def validate_email_value(value: str) -> None:
        """Syntax only. Isolated observations do not acquire central storage rights."""
        from .contacts import valid_email
        if not valid_email(value,value.rsplit('@',1)[-1]):raise ValueError('invalid_business_email')

    def _validate(self,p: Proposal) -> None:
        if p.source_provider not in {'overture','manual','official_website','sg_acra'} or p.license_status!='permitted':
            raise ValueError('central_evidence_license_denied')
        validate_source_url(p.source_url)
        company=self.session.get(Company,p.company_id)
        if not company: raise ValueError('company_not_found')
        if p.source_provider=='sg_acra':
            from ..b2b_sources.acra.service import registry_evidence_allowed
            if not registry_evidence_allowed(self.session,p):raise ValueError('acra_registration_evidence_required')
        if p.source_provider=='overture':
            from ..models import SourceRecord
            from ..quality import license_status
            sources=self.session.scalars(select(SourceRecord).where(SourceRecord.company_id==p.company_id,
                SourceRecord.source_provider=='overture')).all()
            if not any(license_status(s)=='known_overture_places' and
                p.source_url==(s.source_url or 'https://docs.overturemaps.org/guides/places/') for s in sources):
                raise ValueError('overture_source_evidence_required')
        if p.business_location_id:
            loc=self.session.get(BusinessLocation,p.business_location_id)
            if not loc or loc.company_id!=p.company_id: raise ValueError('location_not_owned')
            if p.field_name not in {'address','region','city'}:raise ValueError('field_not_location_scoped')
        if p.field_name=='address' and not p.business_location_id: raise ValueError('location_required')
        if p.field_name=='country_code' and p.field_value!=company.country_code:
            raise ValueError('country_conflict_requires_entity_review')
        if p.field_name=='website':
            value=p.field_value
            if p.source_provider=='overture' and value.startswith('http://'):value='https://'+value[7:]
            validate_url(value)
        if p.field_name=='phone':
            from .contacts import normalize_phone
            if normalize_phone(p.field_value,company.country_code)!=p.field_value:raise ValueError('invalid_phone_format')
        if p.field_name=='email':
            self.validate_email_value(p.field_value)
        limits={'company_name':500,'country_code':2,'region':200,'city':200,'phone':100,'email':300,'industry_category':120}
        if len(p.field_value)>limits.get(p.field_name,1000):raise ValueError('field_value_too_long')
        if p.source_provider=='official_website':
            grant=self.session.get(WebsitePermission,p.permission_id) if p.permission_id else None
            if (not grant or grant.company_id!=p.company_id or grant.access_status!='permitted'
                    or grant.storage_status!='permitted' or not grant.rights_basis or not grant.actor
                    or grant.identity_status not in {'human_confirmed','machine_supported'}
                    or website_domain(grant.website_url)!=website_domain(p.source_url)):
                raise ValueError('website_permission_required')
        if p.source_provider=='manual' and not p.reviewer: raise ValueError('independent_reviewer_required')

    def _target(self,e):
        return self.session.get(BusinessLocation,e.business_location_id) if e.business_location_id else self.session.get(Company,e.company_id)

    def _fact(self,e):
        return self.session.scalar(select(CompanyFact).where(CompanyFact.company_id==e.company_id,
            CompanyFact.scope==(e.business_location_id or 'company'),CompanyFact.field_name==e.field_name))

    def _value(self,e):
        target=self._target(e)
        if hasattr(target,e.field_name):return getattr(target,e.field_name)
        fact=self._fact(e)
        return fact.field_value if fact else None

    def propose(self,p: Proposal) -> FieldEvidence:
        self._validate(p)
        fingerprint=hashlib.sha256(json.dumps([p.company_id,p.business_location_id,p.field_name,
            p.field_value,p.source_provider,p.source_url,p.permission_id,p.rights_basis],ensure_ascii=False).encode()).hexdigest()
        existing=self.session.scalar(select(FieldEvidence).where(FieldEvidence.fingerprint==fingerprint))
        if existing:return existing
        e=FieldEvidence(**p.model_dump(),fingerprint=fingerprint)
        prior=self._value(e)
        e.verification_status='conflict' if prior not in (None,'',e.field_value) else 'pending'
        self.session.add(e);self.session.flush()
        self.submit(e.evidence_id)
        return e

    def submit(self,evidence_id: str) -> str:
        e=self.session.get(FieldEvidence,evidence_id)
        if not e: raise ValueError('evidence_not_found')
        item=self.session.scalar(select(ReviewItem).where(ReviewItem.source_provider=='company_enrichment',
                ReviewItem.source_record_id==e.evidence_id,ReviewItem.reason=='field_update'))
        if not item:
            item=ReviewItem(source_provider='company_enrichment',source_record_id=e.evidence_id,
                candidate_company_id=e.company_id,reason='field_update',
                evidence_json=json.dumps({'evidence_id':e.evidence_id,'field_name':e.field_name}))
            self.session.add(item);self.session.flush()
        return item.id

    def _snapshot(self,e):
        f=self._fact(e)
        return {'value':self._value(e),'fact':{'value':f.field_value,'evidence_id':f.evidence_id} if f else None,
                'status':e.verification_status,'reviewer':e.reviewer,
                'verified_at':(e.verified_at.replace(tzinfo=timezone.utc) if e.verified_at.tzinfo is None else e.verified_at).isoformat() if e.verified_at else None}

    def _restore(self,e,state):
        target=self._target(e)
        if hasattr(target,e.field_name): setattr(target,e.field_name,state['value'])
        if e.field_name=='company_name':target.normalized_name=normalize_name(target.company_name)
        if e.field_name=='website':target.website_domain=website_domain(target.website)
        fact=self._fact(e)
        if state['fact']:
            if not fact:
                fact=CompanyFact(company_id=e.company_id,scope=e.business_location_id or 'company',field_name=e.field_name)
                self.session.add(fact)
            fact.field_value=state['fact']['value'];fact.evidence_id=state['fact']['evidence_id'];fact.updated_at=utcnow()
        elif fact:self.session.delete(fact)
        e.verification_status=state['status'];e.reviewer=state['reviewer']
        from datetime import datetime
        e.verified_at=datetime.fromisoformat(state['verified_at']) if state['verified_at'] else None
        self.session.get(Company,e.company_id).updated_at=utcnow()
        review=self.session.get(ReviewItem,self.submit(e.evidence_id))
        review.status={'approved':'confirmed_related','auto_applied':'confirmed_related','rejected':'rejected'}.get(state['status'],'open')
        self.session.flush()

    def _event(self,e,action,actor,reason,before,after,operation_id=None,reverses=None):
        if not actor.strip() or not reason.strip() or len(actor)>120 or len(reason)>1000:
            raise ValueError('actor_and_reason_required')
        op=operation_id or str(uuid4())
        if self.session.scalar(select(FieldAction.id).where(FieldAction.operation_id==op)):raise ValueError('duplicate_operation')
        a=FieldAction(evidence_id=e.evidence_id,operation_id=op,action=action,actor=actor,reason=reason,
            before_json=json.dumps(before),after_json=json.dumps(after),reverses_action_id=reverses)
        self.session.add(a);self.session.flush();return a

    def decide(self,evidence_id: str,action: str,actor: str,reason: str,*,resolve_conflict: bool=False,operation_id: str | None=None,automatic: bool=False) -> FieldAction:
        e=self.session.get(FieldEvidence,evidence_id)
        if not e:raise ValueError('evidence_not_found')
        if action not in {'accept','reject','defer'}:raise ValueError('invalid_field_action')
        if action=='accept':self._validate(Proposal(**{k:getattr(e,k) for k in Proposal.model_fields}))
        if operation_id and self.session.scalar(select(FieldAction.id).where(FieldAction.operation_id==operation_id)):
            raise ValueError('duplicate_operation')
        if not actor.strip() or not reason.strip():raise ValueError('actor_and_reason_required')
        if automatic and (e.confidence<0.95 or e.field_name not in {'website','phone','email'}):raise ValueError('auto_update_not_supported')
        before=self._snapshot(e); after=dict(before)
        if action!='accept' and before['fact'] and before['fact']['evidence_id']==e.evidence_id:
            raise ValueError('undo_active_update_before_rejection')
        if action=='accept':
            if before['value'] not in (None,'',e.field_value) and (not resolve_conflict or automatic):raise ValueError('field_conflict_requires_review')
            after.update(value=e.field_value,fact={'value':e.field_value,'evidence_id':e.evidence_id},
                         status='auto_applied' if automatic else 'approved',reviewer=actor,verified_at=utcnow().isoformat())
        else:after.update(status='rejected' if action=='reject' else 'pending',reviewer=actor)
        a=self._event(e,action,actor,reason,before,after,operation_id)
        self._restore(e,after)
        return a

    def undo(self,action_id: str,actor: str,reason: str) -> FieldAction:
        a=self.session.get(FieldAction,action_id)
        if not a or a.action=='undo':raise ValueError('action_not_reversible')
        e=self.session.get(FieldEvidence,a.evidence_id)
        latest=self.session.scalar(select(FieldAction.id).where(FieldAction.evidence_id==e.evidence_id).order_by(FieldAction.created_at.desc(),FieldAction.id.desc()))
        if latest!=a.id or self._snapshot(e)!=json.loads(a.after_json):raise ValueError('field_changed_since_action')
        before=json.loads(a.before_json);before.pop('_api',None); current=self._snapshot(e)
        undo=self._event(e,'undo',actor,reason,current,before,reverses=a.id)
        self._restore(e,before);return undo

    def facts(self,company_id: str) -> dict:
        return {f.field_name if f.scope=='company' else f'{f.scope}:{f.field_name}':
                {'value':f.field_value,'evidence_id':f.evidence_id,'scope':f.scope}
                for f in self.session.scalars(select(CompanyFact).where(CompanyFact.company_id==company_id))}
