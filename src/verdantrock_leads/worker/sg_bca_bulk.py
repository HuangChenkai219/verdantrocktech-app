"""Product-specific DEV_LOCAL supplement for one bounded, memory-only BCA sample."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID

from ..b2b_sources.acra.network_environment import network_permission
from ..b2b_sources.models import RightsGrant
from ..lead_collection import sg_bca_bulk as bulk
from ..lead_collection.contracts import fingerprint
from . import dev_standing as dev
from . import sg_bca as bca
from .acra_standing import _latest
from .contracts import SG_BCA_PROVIDER, WorkerError

KIND = 'dev_bca_contact_revision'
ACTION = 'dev_bca_contact_review'
PRODUCT = 'sg_bca_contractors'
PARSER = 'sg_bca_bulk.v2'


def supplement(parent, revision, issued):
    until = min(issued + timedelta(minutes=30), datetime.fromisoformat(parent['valid_until']))
    if (parent['revoked'] or parent['policy'] != dev.POLICY or parent['automatic']
            or parent['maximum_cost_microusd'] != 0 or parent['binding']['profile'] != 'DEV_LOCAL'
            or not datetime.fromisoformat(parent['issued_at']) <= issued < until):
        raise WorkerError('authorization_scope')
    rights = RightsGrant(provider_id=SG_BCA_PROVIDER, product_id=PRODUCT, dataset_id=bca.DATASET_ID,
        contract_reference=dev.POLICY + ' | BCA Listing of Registered Contractors, public business contacts only',
        license_url=bca.LICENCE, countries=['SG'], identity_kinds=['legal_entity'],
        fields=['company_name', 'address', 'industry_category', 'phone'],
        commercial_internal='permitted', b2b_prospecting='permitted', retention='denied',
        retention_note='CN local memory only. Retain aggregate counts and execution audit only.',
        restricted_for_marketing=True, crm_storage='denied', csv_export='denied',
        reviewer=parent['binding']['owner'], reviewed_at=issued, expires_at=until)
    return dict(policy=dev.POLICY, parent=parent['revision'], binding=parent['binding'], revision=str(revision),
                issued_at=issued.isoformat(), valid_until=until.isoformat(), revoked=False, automatic=False,
                maximum_cost_microusd=0, source=bca.SOURCE, catalogue_through=bca.CATALOGUE_THROUGH,
                grant=rights.model_dump(mode='json'), query=bulk.request_plan(), parser=PARSER,
                actions=['acquire', 'analyze', 'compare_permitted_formal_ids'], business_writes=False)


def latest(owner, service):
    parent, binding = dev.latest(owner, service)
    with owner.service.connect() as con:
        value, actor = _latest(con, SimpleNamespace(management=owner.service), KIND, ACTION)
    if not value:
        raise WorkerError('authorization_missing')
    if value.get('revoked'):
        raise WorkerError('authorization_revoked')
    expected = supplement(parent, UUID(value['revision']), datetime.fromisoformat(value['issued_at']))
    if (actor != binding['owner'] or value not in (expected, dict(expected, parser='sg_bca_bulk.v1'))):
        raise WorkerError('authorization_scope')
    return value


@dataclass(frozen=True)
class Ticket:
    operation_id: UUID
    owner_id: UUID
    issued_at: datetime
    valid_until: datetime
    synthetic: bool
    evidence_candidate_id: None = None
    evidence_enterprise: None = None


class BulkLookup(bca.BcaLookup):
    operation = 'bca_cr10b_bulk'
    operations = frozenset({operation})
    parser_version = PARSER

    def __init__(self, service, operation, actor, issued, until, *, owner=None, fixture_transport=None, baseline=None):
        synthetic = fixture_transport is not None
        if service.collection_only or (owner is None) != synthetic or fixture_transport is bca._get:
            raise WorkerError('authorization_scope')
        self.owner = owner
        self.worker_path = service.path
        self.transport = fixture_transport if synthetic else bca._get
        self.decision = Ticket(UUID(str(operation)), UUID(str(actor)), issued, until, synthetic)
        self.value = dict(query=bulk.request_plan(), synthetic=True) if synthetic else latest(owner, service)
        self._configure(service, self.decision, fingerprint(self.value), ['registry_identity', 'contact_evidence'],
                        dev.POLICY + ' CR10B business phone sample')
        self.baseline = baseline
        self.summary = None
        self.verify(service)

    def verify(self, service):
        ticket = self.decision
        if not ticket.issued_at <= service.clock() < ticket.valid_until:
            raise WorkerError('authorization_expired')
        if ticket.synthetic:
            return
        value = latest(self.owner, service)
        if (value['parser'] != PARSER or value != self.value or self.permission_version != fingerprint(value)
                or value['revision'] != str(ticket.operation_id) or value['binding']['owner'] != str(ticket.owner_id)
                or value['issued_at'] != ticket.issued_at.isoformat() or value['valid_until'] != ticket.valid_until.isoformat()
                or self.transport is not bca._get):
            raise WorkerError('authorization_scope')

    def stage(self, service):
        if not self.decision.synthetic:
            from windows_dev import get_local_api, validate_local
            config = validate_local(self.owner.directory)
            if (network_permission(explicitly_authorized=True) != 'explicitly_authorized'
                    or get_local_api(config['port'], '/v1/health')['data'].get('startup_profile') != 'DEV_LOCAL_NORMAL'):
                raise WorkerError('real_network_disabled')
        return bca._stage(service, self)

    def query(self):
        return bulk.request_plan()

    def decode(self, body):
        sample = bulk.parse(body)
        day = self.decision.issued_at.astimezone(timezone(timedelta(hours=8))).date()
        self.summary = bulk.metrics(sample, day, self.baseline)
        return sample
