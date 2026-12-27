"""CRM v1 DTOs. No source permissions or employee roles are accepted from clients."""
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

Text = Annotated[str, Field(min_length=1, max_length=300)]
Country = Annotated[str, Field(pattern=r'^[A-Z]{2}$')]

class Dto(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

class SiteWrite(Dto):
    id: UUID
    name: Text
    address: str = Field(default='', max_length=1000)

class DemandWrite(Dto):
    site_id: UUID | None = None
    product: Text
    scenario: str = Field(default='', max_length=300)
    quantity: Decimal | None = Field(default=None,ge=0,max_digits=18,decimal_places=6)
    unit: str = Field(default='', max_length=40)
    notes: str = Field(default='', max_length=1000)

class ContactWrite(Dto):
    id: UUID | None = None
    name: Text
    email: str = Field(default='', max_length=254)
    phone: str = Field(default='', max_length=80)
    title: str = Field(default='', max_length=150)
    role: str = Field(default='', max_length=150)
    wechat: str = Field(default='', max_length=120)
    primary: bool = False
    site_id: UUID | None = None

class CustomerWrite(Dto):
    name: Text
    country_code: Country
    owner_id: UUID
    registration_id: str = Field(default='', max_length=80)
    website: str = Field(default='', max_length=500)
    address: str = Field(default='', max_length=1000)
    industry: str = Field(default='', max_length=150)
    status: Literal['prospect','active','inactive'] = 'prospect'
    notes: str = Field(default='', max_length=5000)
    contacts: list[ContactWrite] = Field(default_factory=list, max_length=50)
    sites: list[SiteWrite] = Field(default_factory=list, max_length=100)
    demands: list[DemandWrite] = Field(default_factory=list, max_length=200)
    independent_basis: str = Field(default='', max_length=300)
    different_entity_confirmed: bool = False

Channel = Literal['phone','wechat','email','visit','meeting','other']

class NextAction(Dto):
    next_plan: str = Field(default='', max_length=5000)
    next_due_at: AwareDatetime | None = None
    next_remind_at: AwareDatetime | None = None
    next_method: Channel = 'phone'

class FollowupWrite(NextAction):
    customer_id: UUID
    content: str = Field(min_length=1, max_length=5000)
    due_at: AwareDatetime
    status: Literal['planned','completed'] = 'planned'
    followed_at: AwareDatetime | None = None
    owner_id: UUID | None = None
    method: Channel = 'other'
    site_id: UUID | None = None
    remind_at: AwareDatetime | None = None
    result: str = Field(default='', max_length=5000)

class FollowupChange(NextAction):
    action: Literal['reschedule','complete','cancel']
    content: str | None = Field(default=None, min_length=1, max_length=5000)
    due_at: AwareDatetime | None = None
    remind_at: AwareDatetime | None = None
    followed_at: AwareDatetime | None = None
    result: str = Field(default='', max_length=5000)

class OpportunityWrite(Dto):
    owner_id: UUID | None = None
    customer_id: UUID
    title: Text
    amount: Decimal = Field(default=Decimal('0'),ge=0,le=Decimal('999999999999.99'),max_digits=14,decimal_places=2,allow_inf_nan=False)
    currency: str = Field(default='SGD',pattern=r'^[A-Z]{3}$')
    stage: Literal['prospecting','qualified','proposal','negotiation','won','lost'] = 'prospecting'
    close_reason: str = Field(default='', max_length=1000)
    notes: str = Field(default='', max_length=5000)
    expected_close_at: AwareDatetime | None = None

class ExportWrite(Dto):
    country_code: Country
    kind: Literal['customers','followups','opportunities'] = 'customers'
    limit: int = Field(default=500,ge=1,le=1000)
    customer_id: UUID | None = None

# Existing SG formal lead IDs and country-qualified directory IDs are different namespaces.
LeadKey = UUID | Annotated[str, Field(pattern=r'^(cn|my|vn):[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$')]


class LeadLinkPreview(Dto):
    lead_id: LeadKey


class IndependentSupplement(Dto):
    independent_basis: Text
    address: str = Field(default='',max_length=1000)
    industry: str = Field(default='',max_length=150)
    website: str = Field(default='',max_length=500)
    notes: str = Field(default='',max_length=5000)


class LeadLinkWrite(Dto):
    lead_id: LeadKey
    preview_revision: str | None = Field(default=None,pattern='^[a-f0-9]{64}$')
    supplement: IndependentSupplement | None = None
    different_entity_confirmed: bool = False
    customer_id: UUID | None = None
    owner_id: UUID | None = None
    confirmed: bool
    reason: str = Field(min_length=1,max_length=1000)

class UnlinkWrite(Dto):
    reason: str = Field(min_length=1,max_length=1000)


class CustomerTarget(Dto):
    id: UUID
    revision: UUID


class CustomerBatch(Dto):
    action: Literal['assign','recycle','restore']
    items: list[CustomerTarget] = Field(min_length=1,max_length=100)
    owner_id: UUID | None = None
    confirmed: bool = Field(strict=True)
