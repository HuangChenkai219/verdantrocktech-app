"""Pure multi-provider planning; never issues authorizations or network calls."""
from collections.abc import Iterable
from pathlib import Path
from decimal import Decimal
from typing import Literal
import yaml
from pydantic import Field, model_validator

from ..b2b_sources.models import SafeModel, Right
from ..multi_source.config import load_provider_config
from ..search_planning.planner import usage_snapshot
from ..search_planning.catalog import load_catalog
from ..search_planning.geography import load_boundary
from ..scanning import build_tiles
from .contracts import CollectionScope, PlanLimits, PlanSnapshot, SourceTask, fingerprint, stable_id, Purpose, REQUIRED_COMPANY_FIELDS
from .errors import LeadError, safe_boundary

CAPABILITIES = {'sg_acra': {'registry_identity'}, 'osm': {'place_discovery', 'facility_discovery'},
                'overture': {'place_discovery'}, 'google_places': set(), 'amap': set(), 'baidu': set()}
FusionMode = Literal['registry_first', 'map_first']


class RegionScope(SafeModel):
    country_code: str
    parent_area_id: str
    grid_size: int = Field(ge=1, le=10)
    tile_index: int = Field(ge=0)
    bbox: tuple[float, float, float, float]
    evidence: str
    facilities_verified: Literal[False]
    industries: list[str]


class Route(SafeModel):
    enabled: bool
    capabilities: list[Purpose]
    mode: Literal['existing_records', 'offline_preparation']
    country_priority: int = Field(ge=0, le=100)
    region_priorities: dict[str, int]
    industry_priorities: dict[str, int]
    combined_priorities: dict[str, int]
    terms_review: Right


class RoutingConfig(SafeModel):
    schema_version: Literal[1]
    regions: dict[str, RegionScope]
    providers: dict[str, Route]

    @model_validator(mode='after')
    def known_capabilities(self):
        for name, route in self.providers.items():
            if name not in CAPABILITIES or not set(route.capabilities) <= CAPABILITIES[name]:
                raise ValueError('unreviewed_provider_capability')
            if (name == 'sg_acra') != (route.mode == 'existing_records'):
                raise ValueError('unsupported_execution_mode')
        return self


class CountrySourceRouter:
    """Compatible orchestration boundary, not a replacement transport/ledger."""
    def __init__(self, config_dir: str | Path, database: Path):
        self.directory, self.database = Path(config_dir), Path(database)
        try:
            self.config = RoutingConfig.model_validate(yaml.safe_load((self.directory/'lead_collection.yaml').read_text(encoding='utf-8')))
            self.providers = load_provider_config(self.directory)
        except (OSError, ValueError, TypeError, yaml.YAMLError):
            raise LeadError('invalid_input') from None

    @staticmethod
    def plan_china(config_dir, *, country_code, provider):
        """Independent municipal and six-city products with distinct signed routes."""
        from .gd_six import PROVIDER, SEEDS
        if country_code != 'CN' or provider not in ('cn_gd_readymix', PROVIDER):
            raise LeadError('scope_not_configured')
        country = load_catalog(config_dir).country(country_code)
        if not country.enabled or country.status == 'paused':
            raise LeadError('scope_not_configured')
        if provider == PROVIDER:
            return tuple(SEEDS)
        return ('yf_active','zj_notice','zj_xls','zj_history')

    @staticmethod
    def plan_vietnam(config_dir, *, country_code, provider):
        if country_code!='VN' or provider not in ('vn_materials','vn_yellowpages','vn_provincial'):
            raise LeadError('scope_not_configured')
        country=load_catalog(config_dir).country(country_code)
        if not country.enabled or country.status=='paused':
            raise LeadError('scope_not_configured')
        if provider=='vn_provincial':
            return ('production_4','production_5','conformity_8','registration_143','conformity_1','enterprises_12')
        if provider=='vn_yellowpages':
            return ('491959','3092245','67210')
        return ('asem','institute','prices','camau','angiang','ag_index')

    @staticmethod
    def plan_cidb(config_dir, *, country_code, provider):
        if country_code != 'MY' or provider != 'cidb':
            raise LeadError('scope_not_configured')
        country = load_catalog(config_dir).country(country_code)
        if not country.enabled or country.status == 'paused':
            raise LeadError('scope_not_configured')
        return ('book', 'local', 'online')

    @staticmethod
    def plan_myhijau(config_dir, *, country_code, provider, available_requests):
        """MY is a national product directory, independent of map tiles and SG grants."""
        from .myhijau import GROUPS
        if country_code!='MY' or provider!='myhijau':
            raise LeadError('scope_not_configured')
        country=load_catalog(config_dir).country(country_code)
        if not country.enabled or country.status=='paused':
            raise LeadError('scope_not_configured')
        return dict(groups=GROUPS, max_requests=min(100,max(0,available_requests)))

    @staticmethod
    def plan_acra_batch(config_dir, selection, limits, batch_id):
        """ACRA identity planning uses explicit datasets and needs no map geometry."""
        from ..b2b_sources.acra.collection_plan import preview

        return preview(Path(config_dir), selection, limits, batch_id)

    def plan_fusion(self, scope: CollectionScope, mode: FusionMode, *, limits: PlanLimits | None = None) -> PlanSnapshot:
        """Order the same bounded source tasks by the selected discovery starting point."""
        if (mode not in {'registry_first', 'map_first'} or scope.country_code != 'SG'
                or not {'registry_identity', 'place_discovery'} <= set(scope.purposes)):
            raise LeadError('invalid_input')
        if scope.providers is not None:
            supported = {'sg_acra', 'osm', 'overture'}
            if (not set(scope.providers) <= supported or 'sg_acra' not in scope.providers
                    or not set(scope.providers) & {'osm', 'overture'}):
                raise LeadError('invalid_input')
        return self.plan(scope, limits=limits, fusion_mode=mode)

    def _region(self, scope: CollectionScope):
        region = self.config.regions.get(scope.region)
        if not region or region.country_code != scope.country_code or not set(scope.industries) <= set(region.industries):
            raise LeadError('scope_not_configured')
        return region

    def plan_missing_company_fields(self, scope: CollectionScope, missing_fields: Iterable[str], *, limits: PlanLimits):
        """Narrow an existing dry run to uncovered fields without granting source access."""
        missing = set(missing_fields)
        if scope.country_code != 'SG' or not missing <= set(REQUIRED_COMPANY_FIELDS):
            raise LeadError('invalid_input')
        self._region(scope)
        wanted = {'name': 'registry_identity', 'address': 'place_discovery'}
        wanted_purposes = {purpose for field, purpose in wanted.items() if field in missing}
        purposes = [purpose for purpose in scope.purposes if purpose in wanted_purposes]
        selected = self.config.providers if scope.providers is None else scope.providers
        providers = [provider for provider in selected
                     if provider in self.config.providers and self.config.providers[provider].enabled
                     and set(purposes).intersection(self.config.providers[provider].capabilities)]
        plan = None
        if providers:
            narrowed = scope.model_copy(update=dict(purposes=purposes, providers=providers))
            plan = self.plan(narrowed, limits=limits).model_dump(mode='json')

        # The attended website workflow has its own exact pages and field grant.
        # These selectors are advice for that review, never a Worker task.
        from ..worker.contracts import SG_WEBSITE_PROVIDER

        website_fields = []
        if 'contact_evidence' in scope.purposes and (scope.providers is None or SG_WEBSITE_PROVIDER in scope.providers):
            from ..enrichment.fusion import WEBSITE_COLLECTION_FIELDS

            for field, selectors in (('name', ('company_name',)), ('company_type', ('industry_category', 'business_role')),
                                     ('business_contact', ('phone', 'email'))):
                if field in missing:
                    website_fields.extend(selector for selector in selectors if selector in WEBSITE_COLLECTION_FIELDS)
        return dict(plan=plan, website_fields_for_review=website_fields,
                    actual_requests=0, authorization_created=False, worker_started=False)

    @safe_boundary
    def plan(self, scope: CollectionScope, *, limits: PlanLimits | None = None,
             fusion_mode: FusionMode | None = None) -> PlanSnapshot:
        limits = limits or PlanLimits()
        region = self._region(scope)
        # Pin the cached geography: a named city point is not an administrative polygon.
        catalog = load_catalog(self.directory)
        area = catalog.area(region.parent_area_id)
        boundary = load_boundary(area)
        tiles = build_tiles(boundary, region.grid_size)
        tile = tiles[region.tile_index] if region.tile_index < len(tiles) else None
        if not tile or tuple(tile.bbox) != region.bbox:
            raise LeadError('scope_not_configured')
        usage = usage_snapshot(self.database)
        names = scope.providers or list(self.config.providers)
        config_hash = fingerprint(dict(routing=self.config.model_dump(mode='json'),
            source=self.providers.model_dump(mode='json'), boundary=area.boundary.model_dump(mode='json')))
        binding = dict(scope=scope.model_dump(mode='json'), limits=limits.model_dump(mode='json'), config_hash=config_hash)
        if fusion_mode is not None:
            binding['fusion_mode'] = fusion_mode
        scope_hash = fingerprint(binding)
        tasks = []
        for name in names:
            route = self.config.providers.get(name)
            blocked = []
            if not route or not route.enabled or name in {'google_places', 'amap', 'baidu'}:
                blocked.append('provider_disabled')
            caps = set(route.capabilities) if route else CAPABILITIES.get(name, set())
            purposes = sorted(set(scope.purposes) & caps)
            if not purposes:
                blocked.append('capability_unavailable')
            mode = route.mode if route else 'offline_preparation'
            versions = []
            if mode == 'existing_records':
                from .bridges import RegistryBridge, session_at
                from ..b2b_sources.acra.config import load_acra
                bridge = RegistryBridge(load_acra(self.directory))
                with session_at(self.database) as session:
                    records, partial = bridge.records(session)
                    if not records:
                        blocked.append('no_existing_registry_candidates')
                    if any(not bridge.view(row).fields for row in records):
                        blocked.append('registry_rights_denied')
                    versions = sorted({bridge.view(row).source_version for row in records if bridge.view(row).source_version})
            request_count = 0 if mode == 'existing_records' else 1
            priority, rule = (route.country_priority, 'country_default') if route else (100, 'disabled')
            if route:
                if scope.region in route.region_priorities:
                    priority, rule = route.region_priorities[scope.region], 'region'
                overrides = {route.industry_priorities[i] for i in scope.industries if i in route.industry_priorities}
                combined = {route.combined_priorities[scope.region+':'+i] for i in scope.industries if scope.region+':'+i in route.combined_priorities}
                for values, label in ((overrides, 'industry'), (combined, 'region_industry')):
                    if len(values) > 1:
                        blocked.append('priority_conflict')
                    elif values:
                        priority, rule = next(iter(values)), label
            if mode != 'existing_records':
                spec = self.providers.providers.get(name)
                if not spec or not spec.enabled:
                    blocked.append('provider_disabled')
                if not spec or scope.country_code not in spec.countries or area.name not in spec.regions:
                    blocked.append('source_scope_not_enabled')
                if not route or route.terms_review != 'permitted':
                    blocked.append('terms_review_required')
                blocked += ['new_execution_authorization_required', 'derivative_rights_review_required']
                source_limits = self.providers.limits.get(name)
                used = usage['providers'].get(name, {})
                if source_limits and used.get('daily_requests', 0) >= source_limits.max_requests_per_day:
                    blocked.append('provider_daily_quota')
                if source_limits and Decimal(used.get('monthly_microusd', 0))/1000000 > source_limits.monthly_budget_usd:
                    blocked.append('provider_monthly_budget')
            tasks.append(SourceTask(task_id=stable_id('source_task', scope_hash, name), provider=name,
                purposes=purposes, mode=mode, priority=priority, priority_rule=rule,
                maximum_requests=request_count, maximum_records=limits.max_records, maximum_bytes=limits.max_bytes,
                estimated_cost_usd=Decimal('0'), blocked_reasons=list(dict.fromkeys(blocked)),
                source_snapshot_versions=versions, local_read_ready=mode == 'existing_records' and not blocked))
        if fusion_mode is None:
            tasks.sort(key=lambda task: (task.priority, task.provider))
        else:
            first = 'registry_identity' if fusion_mode == 'registry_first' else 'place_discovery'
            tasks.sort(key=lambda task: (first not in task.purposes, task.priority, task.provider))
        requests_left = limits.max_requests
        for task in tasks:
            if task.maximum_requests > requests_left:
                task.blocked_reasons.append('batch_request_limit')
            else:
                requests_left -= task.maximum_requests
        return PlanSnapshot(plan_id=stable_id('plan', scope_hash), scope_hash=scope_hash,
            scope=scope, tasks=tasks, limits=limits)
