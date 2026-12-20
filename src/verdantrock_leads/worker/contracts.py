"""Small M3-facing commands. No ORM, secret handles or provider contents."""
from datetime import date, datetime
from typing import Literal
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator
from ..b2b_sources.models import SafeModel
from ..lead_collection.contracts import CollectionScope, PlanLimits, fingerprint
from ..b2b_sources.acra.version_binding import FixedSelection
from ..b2b_sources.acra.pinned_csv import PINNED_CSV_CODES
from ..lead_collection.provider_protocol import ProviderQuery

WEBSITE_FIXTURE_PROVIDER = 'website_enrichment_fixture'
DEV_WEBSITE_PROVIDER = 'website_enrichment_dev'
SG_WEBSITE_PROVIDER = 'sg_official_website'
SG_BCA_PROVIDER = 'sg_bca'
CONTACT_FOOTER_OPERATION = 'b25b0e34-3dd4-416d-aaa7-ddfc8eb24ea0'

CODES = {'legacy_workspace_retired','queue_guard_upgrade_required','queue_write_scope_required','queue_guard_definition_conflict','not_found','invalid_input','protected_database','authority_path_mismatch','already_initialized',
    'database_unavailable','plan_paused','real_network_disabled','scope_changed','revision_conflict',
    'authorization_missing','authorization_expired','authorization_revoked','authorization_scope',
    'source_rights','source_version_changed','frequency_limit','run_budget','request_budget','cost_budget',
    'lease_lost','cancelled','task_timeout','unsafe_resume','handler_failed','waiting','completed',
    'interrupted','worker_stopped','step_conflict','operation_conflict','resource_limit','schema_version',
    'provider_error','provider_request_mapped','provider_checkpoint','provider_completed',
    'run_paused','emergency_stopped','configuration_changed','configuration_unpinned',
    'authorization_paused','price_unapproved','concurrency_budget','rate_limit_busy',
    'csv_evidence_cleanup_failed',
    'dataset_identity_changed','dataset_manager_changed','release_time_changed','projection_changed',
    'full_schema_changed','release_properties_changed','metadata_invalid','metadata_update_time',
    'metadata_dataset_identity','metadata_manager_missing','metadata_schema_missing','metadata_field_mapping',
    'metadata_full_schema_structure','metadata_catalog_order_mismatch','metadata_projection_mismatch',
    'metadata_projected_types_missing','metadata_content_type','api_http_error','identity_ambiguous',
    'identity_unverified','datastore_rejected','response_format','response_read','file_receive_deadline','schema_changed','response_limit',
    'record_limit','overture_http_error','overture_range_invalid','overture_asset_changed',
    'overture_network_prohibited'} | PINNED_CSV_CODES


class WorkerError(Exception):
    def __init__(self, code):
        self.code = code if code in CODES else 'handler_failed'
        super().__init__(self.code)


class DailySchedule(SafeModel):
    timezone: str = 'UTC'
    local_time: str = Field(default='09:00:00', pattern=r'^\d\d:\d\d:\d\d$')
    local_times: list[str] | None = Field(default=None, min_length=1, max_length=24)
    anchor_date: date
    every_days: int = Field(default=1, ge=1, le=365)
    missed_policy: Literal['skip','coalesce'] = 'skip'
    grace_seconds: int = Field(default=60, ge=0, le=86400)

    @field_validator('timezone')
    @classmethod
    def known_zone(cls,value):
        try: ZoneInfo(value)
        except (ZoneInfoNotFoundError,ValueError):raise ValueError('timezone_unavailable') from None
        return value

    @field_validator('local_time')
    @classmethod
    def valid_time(cls,value):
        h,m,s=map(int,value.split(':'))
        if h>23 or m>59 or s>59:raise ValueError('invalid_time')
        return value

    @field_validator('local_times')
    @classmethod
    def valid_times(cls,values):
        import re
        if values is None:return None
        result=[]
        for value in values:
            if not re.fullmatch(r'\d\d:\d\d(?::\d\d)?',value):raise ValueError('invalid_time')
            normalized=value if len(value)==8 else value+':00'
            cls.valid_time(normalized)
            if normalized in result:raise ValueError('duplicate_time')
            result.append(normalized)
        return sorted(result)


class OvertureRangeLimits(PlanLimits):
    """Resource ceilings for one approved Singapore source asset."""

    profile: Literal['sg_overture_range_v1', 'sg_overture_range_v2', 'sg_overture_range_v3'] = 'sg_overture_range_v1'
    max_requests: int = Field(ge=3, le=224)
    max_bytes: int = Field(ge=1024, le=32 * 1024**2)
    max_records: int = Field(ge=1, le=100)
    max_cost_usd: Literal[0] = 0

    @model_validator(mode='after')
    def validate_profile_ceiling(self):
        prior_ceiling = {'sg_overture_range_v1':24, 'sg_overture_range_v2':48}
        if self.max_requests > prior_ceiling.get(self.profile,224):
            raise ValueError('overture_profile_request_ceiling')
        return self


class AcraWideProjectionLimits(PlanLimits):
    profile: Literal['acra_nine_column_measurement_v1'] = 'acra_nine_column_measurement_v1'
    max_requests: Literal[6] = 6
    max_bytes: int = Field(ge=1, le=64 * 1024**2 + 5 * 65_536)
    max_records: int = Field(ge=1, le=5_000)
    max_cost_usd: Literal[0] = 0


class SgPbfLimits(PlanLimits):
    profile: Literal['sg_geofabrik_contact_v1','sg_bbbike_contact_v1'] = 'sg_geofabrik_contact_v1'
    max_requests: Literal[2] = 2  # One checksum, one PBF. Neither may be retried.
    max_bytes: Literal[260000000,67108864] = 260000000
    max_records: Literal[5000,50] = 5000
    max_cost_usd: Literal[0] = 0

    @model_validator(mode='after')
    def fixed_file_bounds(self):
        bounds = (67108864,50) if self.profile=='sg_bbbike_contact_v1' else (260000000,5000)
        if (self.max_bytes,self.max_records)!=bounds:
            raise ValueError('osm_pbf_scope_required')
        return self


class TaskSpec(SafeModel):
    scope: CollectionScope
    provider: str = Field(pattern=r'^[a-z0-9_-]{1,60}$')
    handler: Literal['offline_fixture','local_query','provider','offline_compiled']
    schedule: DailySchedule
    limits: PlanLimits | OvertureRangeLimits | AcraWideProjectionLimits | SgPbfLimits = Field(default_factory=lambda:PlanLimits(max_requests=0))
    timeout_seconds: int = Field(default=60, ge=1, le=3600)
    fixture_steps: int = Field(default=3, ge=1, le=100)
    step_delay_seconds: float = Field(default=0, ge=0, le=20)
    source_database: str | None = Field(default=None, max_length=1000, repr=False)
    osm_database: str | None = Field(default=None, max_length=1000, repr=False)
    acra_selection: FixedSelection | None = None
    compiled_query: ProviderQuery | None = None
    compile_hash: str | None = Field(default=None,pattern=r'^[a-f0-9]{64}$')
    website_permission_id: str | None = Field(default=None, pattern=r'^[a-f0-9-]{36}$', exclude_if=lambda value: value is None)
    overture_scope_sha256: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$', exclude_if=lambda value: value is None)
    acra_wide_scope_sha256: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$', exclude_if=lambda value: value is None)
    bca_scope_sha256: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$', exclude_if=lambda value: value is None)
    osm_email_scope_sha256: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$', exclude_if=lambda value: value is None)
    osm_pbf_scope_sha256: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$', exclude_if=lambda value: value is None)

    @model_validator(mode='after')
    def exact_provider(self):
        if self.scope.providers != [self.provider]:raise ValueError('explicit_single_provider_required')
        if self.bca_scope_sha256 is not None or self.provider == SG_BCA_PROVIDER:
            scale = (self.scope.industries == ['bca_materials_supply']
                     and self.scope.purposes == ['registry_identity', 'contact_evidence'])
            if (not self.bca_scope_sha256 or self.provider != SG_BCA_PROVIDER or self.handler != 'provider'
                    or self.scope.country_code != 'SG' or self.scope.region != 'Singapore'
                    or self.scope.purposes not in (['registry_identity'], ['registry_identity', 'contact_evidence'])
                    or not scale and self.scope.industries != ['contractor_directory']
                    or self.source_database or self.osm_database or self.acra_selection
                    or self.limits.max_requests != 1 or
                    (not 1 <= self.limits.max_records <= 100 if scale else self.limits.max_records != 10)
                    or self.limits.max_bytes != 262144 or self.limits.max_cost_usd != 0):
                raise ValueError('bca_directed_scope_required')
        if self.acra_wide_scope_sha256 is not None or isinstance(self.limits, AcraWideProjectionLimits):
            if (not self.acra_wide_scope_sha256 or type(self.limits) is not AcraWideProjectionLimits
                    or self.provider != 'sg_acra' or self.handler != 'provider'
                    or self.scope.country_code != 'SG' or self.scope.region != 'Singapore'
                    or self.scope.purposes != ['registry_identity'] or self.acra_selection
                    or self.source_database or self.osm_database):
                raise ValueError('acra_wide_scope_required')
        if self.overture_scope_sha256 is not None or isinstance(self.limits, OvertureRangeLimits):
            if (not self.overture_scope_sha256 or type(self.limits) is not OvertureRangeLimits
                    or self.provider != 'overture' or self.handler != 'provider'
                    or self.scope.country_code != 'SG' or self.scope.region != 'Singapore'
                    or self.scope.purposes != ['place_discovery']
                    or self.source_database or self.osm_database or self.acra_selection):
                raise ValueError('overture_regional_scope_required')
        if self.provider in {WEBSITE_FIXTURE_PROVIDER, DEV_WEBSITE_PROVIDER, SG_WEBSITE_PROVIDER}:
            if (self.handler != 'provider' or not self.website_permission_id or self.scope.purposes != ['contact_evidence']
                    or self.source_database or self.osm_database or self.acra_selection or self.limits.max_cost_usd != 0):
                raise ValueError('website_fixture_scope_required')
            if self.provider == SG_WEBSITE_PROVIDER and (self.scope.country_code != 'SG' or self.scope.region != 'Singapore'):
                raise ValueError('website_singapore_scope_required')
        elif self.website_permission_id is not None:
            raise ValueError('website_fixture_provider_required')
        if self.handler=='offline_fixture' and self.provider not in {'fixture','fixture_b'}:raise ValueError('fixture_provider_required')
        if self.handler=='local_query' and (self.provider!='sg_acra' or not self.source_database or not self.osm_database):
            raise ValueError('registry_read_paths_required')
        if self.osm_pbf_scope_sha256 or isinstance(self.limits, SgPbfLimits):
            if (not self.osm_pbf_scope_sha256 or type(self.limits) is not SgPbfLimits
                    or self.provider!='osm' or self.handler!='provider' or self.scope.country_code!='SG'
                    or self.scope.region!='sg_osm_pbf_review' or self.scope.purposes!=['contact_evidence']
                    or self.scope.industries!=['ready_mix_concrete','precast_concrete','cement','mineral_materials']
                    or self.osm_email_scope_sha256 or self.source_database or self.osm_database
                    or self.compiled_query or self.compile_hash or self.acra_selection):
                raise ValueError('osm_pbf_scope_required')
        elif self.osm_email_scope_sha256:
            if (self.provider != 'osm' or self.handler != 'provider' or self.scope.country_code != 'SG'
                    or self.scope.region != 'sg_west_tile8' or self.scope.purposes != ['contact_evidence']
                    or self.scope.industries != ['ready_mix_concrete','precast_concrete','cement']
                    or self.compiled_query or self.compile_hash or self.source_database or self.osm_database
                    or self.acra_selection or self.limits not in (PlanLimits(max_requests=2,max_records=20,max_bytes=131072),
                                                                 PlanLimits(max_requests=1,max_records=10,max_bytes=65536))):
                raise ValueError('osm_email_scope_required')
        elif self.handler=='offline_compiled' or self.handler=='provider' and self.provider=='osm':
            query=self.compiled_query
            if (query is None or self.compile_hash is None or self.provider not in {'osm','overture'} or
                query.provider!=self.provider or query.country_code!=self.scope.country_code or query.region!=self.scope.region or
                self.scope.industries!=[query.industry] or self.scope.purposes!=query.purposes or query.budget!=self.limits or
                self.acra_selection is not None):raise ValueError('compiled_scope_mismatch')
        elif self.compiled_query is not None or self.compile_hash is not None:raise ValueError('compiled_handler_required')
        return self


class StandingAuthorization(SafeModel):
    authorization_id: str = Field(default_factory=lambda:'m2_fixture_'+str(uuid4()),pattern=r'^m2_(?:fixture|owner)_[a-f0-9-]{36}$')
    authority_id: str
    scope_hash: str = Field(pattern=r'^[a-f0-9]{64}$')
    valid_from: datetime
    valid_until: datetime
    minimum_interval_seconds: int = Field(ge=1, le=31536000)
    maximum_runs: int = Field(ge=1, le=100000)
    maximum_requests: int = Field(ge=0, le=100000)
    maximum_requests_per_run: int = Field(ge=0, le=1000)
    maximum_requests_per_day: int = Field(ge=0, le=10000)
    maximum_cost_microusd: int = Field(ge=0, le=1000000000)
    license_version: str = Field(pattern=r'^[a-zA-Z0-9_.:-]{1,100}$')
    version_policy: Literal['discover_then_lock','pinned'] = 'discover_then_lock'
    pinned_version: str | None = Field(default=None,max_length=100)
    synthetic: Literal[True] = True
    actor: str = Field(min_length=1,max_length=120,repr=False)
    reference: str = Field(min_length=10,max_length=500,repr=False)

    @model_validator(mode='after')
    def expiration(self):
        if self.valid_until<=self.valid_from:raise ValueError('invalid_validity')
        if self.version_policy=='pinned' and not self.pinned_version:raise ValueError('pinned_version_required')
        return self


class DevWebsiteAuthorization(StandingAuthorization):
    """One Owner-authorized DEV_LOCAL trial; never an executable standing source grant."""

    authorization_id: str = Field(default_factory=lambda: 'dev_website_' + str(uuid4()),
                                  pattern=r'^dev_website_[a-f0-9-]{36}$')
    synthetic: Literal[False] = False
    maximum_runs: Literal[1] = 1
    maximum_cost_microusd: Literal[0] = 0


class SgWebsiteAuthorization(DevWebsiteAuthorization):
    authorization_id: str = Field(pattern=r'^sg_website_once_[a-f0-9-]{36}$')


class DevPbfDelegation(StandingAuthorization):
    """Per-run ticket derived from the audited DEV_LOCAL revision, never a fixture."""
    authorization_id: str = Field(pattern=r'^dev_bb_[a-f0-9-]{36}$')
    synthetic: Literal[False] = False
    maximum_runs: Literal[1] = 1
    maximum_requests: Literal[2] = 2
    maximum_requests_per_run: Literal[2] = 2
    maximum_requests_per_day: Literal[2] = 2
    maximum_cost_microusd: Literal[0] = 0


class SgPbfAuthorization(StandingAuthorization):
    authorization_id: Literal['sg_geofabrik_contact_01','sg_bbbike_contact_01'] = 'sg_geofabrik_contact_01'
    synthetic: Literal[False] = False
    maximum_runs: Literal[1] = 1
    maximum_requests: Literal[2] = 2
    maximum_requests_per_run: Literal[2] = 2
    maximum_requests_per_day: Literal[2] = 2
    maximum_cost_microusd: Literal[0] = 0


class OsmEmailAuthorization(StandingAuthorization):
    authorization_id: Literal['sg_osm_mail_01','sg_osm_contact_only_01']
    synthetic: Literal[False] = False
    maximum_runs: Literal[1] = 1
    maximum_requests: Literal[1,2] = 2
    maximum_requests_per_run: Literal[1,2] = 2
    maximum_requests_per_day: Literal[2] = 2
    maximum_cost_microusd: Literal[0] = 0

    @model_validator(mode='after')
    def exact_mail_budget(self):
        count = 1 if self.authorization_id == 'sg_osm_contact_only_01' else 2
        if self.maximum_requests != count or self.maximum_requests_per_run != count:
            raise ValueError('osm_email_scope_required')
        return self


class BcaLookupAuthorization(StandingAuthorization):
    authorization_id: str = Field(pattern=r'^sg_bca_once_[a-f0-9-]{36}$')
    synthetic: bool
    maximum_runs: Literal[1] = 1
    maximum_requests: Literal[1] = 1
    maximum_requests_per_run: Literal[1] = 1
    maximum_requests_per_day: Literal[1] = 1
    maximum_cost_microusd: Literal[0] = 0


class AcraCDownloadAuthorization(StandingAuthorization):
    authorization_id: str = Field(pattern=r'^acra_c_download_[a-f0-9-]{36}$')
    synthetic: Literal[False] = False
    maximum_runs: Literal[1] = 1
    maximum_requests: Literal[6] = 6
    maximum_requests_per_run: Literal[6] = 6
    maximum_requests_per_day: Literal[6] = 6
    maximum_cost_microusd: Literal[0] = 0
    minimum_interval_seconds: Literal[13] = 13


class AcraCObservedAuthorization(AcraCDownloadAuthorization):
    authorization_id: str = Field(pattern=r'^acra_c_observed_[a-f0-9-]{36}$')
    version_policy: Literal['discover_then_lock']


class AcraCollectionAuthorization(AcraCObservedAuthorization):
    authorization_id: str = Field(pattern=r'^acra_collection_once_[a-f0-9-]{36}$')
    maximum_requests_per_day: int = Field(ge=12,le=30)


class AcraIdentityAuthorization(StandingAuthorization):
    authorization_id: str = Field(pattern=r'^acra_identity_once_[a-f0-9-]{36}$')
    synthetic: Literal[False] = False
    maximum_runs: Literal[1] = 1
    maximum_requests: Literal[2] = 2
    maximum_requests_per_run: Literal[2] = 2
    maximum_requests_per_day: Literal[2] = 2
    maximum_cost_microusd: Literal[0] = 0
    minimum_interval_seconds: Literal[13] = 13


class AcraWideProjectionAuthorization(AcraCObservedAuthorization):
    authorization_id: str = Field(pattern=r'^acra_wide_once_[a-f0-9-]{36}$')
    maximum_requests_per_day: int = Field(ge=6, le=30)


class OvertureRangeAuthorization(StandingAuthorization):
    """Single use, exact asset and data-use terms bound via the task scope."""

    authorization_id: str = Field(pattern=r'^sg_overture_range_[a-f0-9-]{36}$')
    synthetic: bool
    maximum_runs: Literal[1] = 1
    maximum_requests: int = Field(ge=3, le=224)
    maximum_requests_per_run: int = Field(ge=3, le=224)
    maximum_requests_per_day: int = Field(ge=3, le=256)
    maximum_cost_microusd: Literal[0] = 0
    version_policy: Literal['pinned'] = 'pinned'


def task_hash(spec:TaskSpec)->str:
    # Preserve pre-M2.1 scope hashes when no provider selection exists.
    excluded={k for k in ('acra_selection','compiled_query','compile_hash') if getattr(spec,k) is None}
    value=spec.model_dump(mode='json',exclude=excluded)
    if spec.schedule.local_times is None:value['schedule'].pop('local_times',None)
    return fingerprint(value)
