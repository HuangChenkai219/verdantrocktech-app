"""Validated global configuration, independent of legacy collector YAML."""
from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
from threading import RLock
import os
from pathlib import Path
import unicodedata
from typing import Literal
from uuid import NAMESPACE_URL, uuid4, uuid5

from pydantic import BaseModel, ConfigDict, Field, model_validator
import yaml


def normal(value: str) -> str:
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())


def stable_id(kind: str, identity: str) -> str:
    return str(uuid5(NAMESPACE_URL, f'verdantrock:planning:{kind}:{identity}'))


class Validated(BaseModel):
    model_config = ConfigDict(extra='forbid', hide_input_in_errors=True, validate_assignment=True)


class Country(Validated):
    code: str = Field(pattern=r'^[A-Z]{2}$')
    iso3: str = Field(pattern=r'^[A-Z]{3}$')
    name: str = Field(min_length=1, max_length=200)
    id: str = ''
    enabled: bool = True
    priority: int = Field(default=10, ge=0, le=100)
    status: Literal['configured','needs_configuration','paused'] = 'needs_configuration'
    languages: list[str] = Field(default_factory=lambda: ['en'])
    source_url: str = 'https://download.geonames.org/export/dump/countryInfo.txt'

    @model_validator(mode='after')
    def identity(self):
        expected = stable_id('country', self.code)
        if self.id and self.id != expected: raise ValueError('Country IDs are generated from ISO code')
        object.__setattr__(self, 'id', expected)
        return self


class BoundaryMetadata(Validated):
    source_url: str
    source_id: str
    version: str
    license: str
    source_license: str
    attribution: str
    updated_at: str
    represented_year: str
    geometry_path: str
    geometry_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    bbox: tuple[float,float,float,float]
    validated: bool = False
    kind: Literal['administrative_polygon','user_rectangle'] = 'administrative_polygon'
    currentness: Literal['source_snapshot','current_confirmed','stale'] = 'source_snapshot'


class Area(Validated):
    country_code: str = Field(pattern=r'^[A-Z]{2}$')
    source_id: str = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    kind: Literal['admin','city','city_state','populated_place']
    admin_level: str | None = Field(default=None, pattern=r'^ADM[0-5]$')
    id: str = ''
    parent_id: str | None = None
    aliases: list[str] = Field(default_factory=list)
    names: dict[str,str] = Field(default_factory=dict)
    enabled: bool = True
    priority: int = Field(default=10, ge=0, le=100)
    status: Literal['configured','needs_configuration','paused'] = 'needs_configuration'
    source_url: str | None = None
    source_license: str | None = None
    identity_verified: bool = False
    boundary: BoundaryMetadata | None = None
    notes: str = ''
    feature_code: str | None = None

    @model_validator(mode='after')
    def identity(self):
        expected = stable_id('area', f'{self.country_code}:{self.source_id}')
        if self.id and self.id != expected: raise ValueError('Area IDs are generated from source identity')
        object.__setattr__(self,'id',expected)
        if self.kind=='city_state' and self.parent_id: raise ValueError('City-state is directly below country')
        if self.boundary and self.boundary.validated and not self.admin_level:
            raise ValueError('Administrative level is required for polygon boundaries')
        return self


class Industry(Validated):
    id: str = Field(pattern=r'^[a-z][a-z0-9_]+$')
    name_en: str
    name_zh: str
    priority: Literal['P1','P2','P3']
    keyword_group_id: str
    legacy_industry_id: str
    synonyms: list[str] = Field(default_factory=list)
    exclusions: list[str] = Field(default_factory=list)
    countries: list[str] = Field(default_factory=list)
    rule_version: str = '5.0'
    enabled: bool = True
    business_role: Literal['producer','distributor','retailer','contractor'] = 'producer'


class Keyword(Validated):
    industry_id: str
    language: str = Field(pattern=r'^[a-z]{2,3}(-[A-Za-z]{2,8})?$')
    text: str = Field(min_length=1, max_length=200)
    country_codes: list[str] = Field(default_factory=list)
    area_id: str | None = None
    kind: Literal['positive','exclude'] = 'positive'
    status: Literal['legacy_approved','reviewed','pending_review'] = 'pending_review'
    evidence: str = Field(min_length=1, max_length=1000)
    enabled: bool = True


class PlanningSettings(Validated):
    languages: list[str] = Field(default_factory=lambda: ['en','zh','ms','id','vi','th','fil','de','fr','it','ar'])
    max_tasks: int = Field(default=30, ge=1, le=500)
    max_tiles: int = Field(default=16, ge=1, le=64)
    grid_size: int = Field(default=4, ge=1, le=8)
    max_parallel_tasks: int = Field(default=1, ge=1, le=4)
    max_records_per_task: int = Field(default=100, ge=1, le=5000)
    max_records_per_plan: int = Field(default=3000, ge=1, le=100000)
    max_read_mb: int = Field(default=8, ge=1, le=16)
    max_keywords_per_rule: int = Field(default=3, ge=1, le=20)
    monthly_total_budget_usd: float = Field(default=1, ge=0, le=1000)
    task_budget_usd: float = Field(default=0.032, ge=0, le=1)
    provider_requests: dict[str,int] = Field(default_factory=lambda: {'overture':1,'osm':1,'google_places':1})
    min_frequency_seconds: dict[str,int] = Field(default_factory=lambda: {'overture':86400,'osm':86400,'google_places':86400})


class Catalog(Validated):
    version: str = '5.0'
    countries: list[Country]
    areas: list[Area]
    industries: list[Industry]
    keywords: list[Keyword]
    settings: PlanningSettings = Field(default_factory=PlanningSettings)

    @model_validator(mode='after')
    def references(self):
        countries={x.code:x for x in self.countries}; areas={x.id:x for x in self.areas}
        industries={x.id:x for x in self.industries}
        if len(countries)!=len(self.countries) or len(areas)!=len(self.areas) or len(industries)!=len(self.industries):
            raise ValueError('Duplicate stable identity')
        aliases={}
        for a in self.areas:
            if a.country_code not in countries: raise ValueError('Invalid area country')
            if a.parent_id:
                p=areas.get(a.parent_id)
                if not p or p.country_code!=a.country_code or p.kind!='admin':
                    raise ValueError('Invalid administrative parent')
                seen={a.id}; node=a
                while node.parent_id:
                    if node.parent_id in seen: raise ValueError('Hierarchy cycle')
                    seen.add(node.parent_id); node=areas[node.parent_id]
                if a.kind=='admin' and a.admin_level and p.admin_level and a.admin_level<=p.admin_level:
                    raise ValueError('Administrative levels must descend')
            for name in [a.name,*a.aliases,*a.names.values()]:
                key=(a.country_code,a.parent_id,a.kind,normal(name))
                if key in aliases and aliases[key]!=a.id: raise ValueError('Duplicate city alias; use source identity')
                aliases[key]=a.id
        keyword_keys={}
        for k in self.keywords:
            if k.industry_id not in industries or set(k.country_codes)-set(countries): raise ValueError('Invalid keyword reference')
            if k.language not in self.settings.languages: raise ValueError('Unconfigured language')
            if k.area_id and (k.area_id not in areas or (k.country_codes and areas[k.area_id].country_code not in k.country_codes)):
                raise ValueError('Invalid keyword area')
            key=(k.industry_id,k.language,tuple(sorted(k.country_codes)),k.area_id,normal(k.text))
            if key in keyword_keys: raise ValueError('Duplicate or conflicting keyword')
            keyword_keys[key]=k.kind
        for industry in self.industries:
            if set(industry.countries)-set(countries): raise ValueError('Invalid industry country')
        return self

    def country(self, value: str) -> Country:
        found=[x for x in self.countries if x.code==value.upper() or x.id==value]
        if len(found)!=1: raise ValueError('Unknown country')
        return found[0]

    def area(self, value: str, country: str | None = None) -> Area:
        found=[x for x in self.areas if (not country or x.country_code==country.upper()) and
               (x.id==value or normal(value) in {normal(n) for n in [x.name,*x.aliases,*x.names.values()]})]
        if len(found)!=1: raise ValueError('Unknown or ambiguous area; specify stable ID and country')
        return found[0]

    def industry(self, value: str) -> Industry:
        found=[x for x in self.industries if x.id==value]
        if len(found)!=1: raise ValueError('Unknown industry')
        return found[0]

    def words(self, industry: str, country: str, area_id: str | None = None, kind: str = 'positive') -> list[Keyword]:
        languages=self.country(country).languages
        candidates=[x for x in self.keywords if x.enabled and x.industry_id==industry and x.kind==kind and
                    x.status!='pending_review' and x.language in languages and
                    (not x.country_codes or country in x.country_codes) and (not x.area_id or x.area_id==area_id)]
        result=[]
        for language in languages:
            group=[x for x in candidates if x.language==language]
            local=[x for x in group if x.area_id==area_id and area_id]
            national=[x for x in group if country in x.country_codes and not x.area_id]
            chosen=local or national or [x for x in group if not x.area_id and not x.country_codes]
            seen=set()
            for x in chosen:
                if normal(x.text) not in seen: result.append(x); seen.add(normal(x.text))
        return result


_catalog_lock = RLock()


@lru_cache(maxsize=1)
def _parse_catalog(text: str) -> Catalog:
    # Same safe YAML constructors, using the accelerated parser when installed.
    return Catalog.model_validate(yaml.load(text, Loader=getattr(yaml, 'CSafeLoader', yaml.SafeLoader)))


def _parsed_catalog(text: str) -> Catalog:
    # The first summary and evidence maintenance can start at the same time.
    with _catalog_lock:
        return _parse_catalog(text)


def load_area(directory: str | Path, identity: str) -> Area:
    """Use the same validated catalog but isolate just the single requested area."""
    text = (Path(directory)/'global_catalog.yaml').read_text(encoding='utf-8')
    return _parsed_catalog(text).area(identity).model_copy(deep=True)


def load_catalog(directory: str | Path) -> Catalog:
    # Re-read the file for each check. Only identical input may reuse parsing;
    # callers edit private copies and still verify boundary files and grants.
    text = (Path(directory)/'global_catalog.yaml').read_text(encoding='utf-8')
    return _parsed_catalog(text).model_copy(deep=True)


class CatalogStore:
    """Validate an entire update before atomic replacement; retain configuration backups."""
    def __init__(self,path: Path): self.path=Path(path)
    def load(self) -> Catalog: return Catalog.model_validate(yaml.safe_load(self.path.read_text(encoding='utf-8')))
    def save(self,catalog: Catalog) -> None:
        value=Catalog.model_validate(catalog.model_dump(mode='json'))
        self.path.parent.mkdir(parents=True,exist_ok=True)
        if self.path.exists():
            directory=self.path.parent/'catalog_backups'; directory.mkdir(exist_ok=True)
            backup=directory/f'{datetime.now(timezone.utc):%Y%m%dT%H%M%S}_{uuid4().hex}.yaml'
            backup.write_bytes(self.path.read_bytes())
        temporary=self.path.with_name(f'.{self.path.name}.{uuid4().hex}.tmp')
        try:
            temporary.write_text(yaml.safe_dump(value.model_dump(mode='json'),allow_unicode=True,sort_keys=False),encoding='utf-8')
            os.replace(temporary,self.path)
        finally:
            if temporary.exists(): temporary.unlink()

    def upsert(self,kind: str,payload: dict) -> str:
        c=self.load(); cls,field={'country':(Country,'countries'),'area':(Area,'areas'),'industry':(Industry,'industries')}[kind]
        value=cls.model_validate(payload); items=getattr(c,field)
        existing=next((i for i,x in enumerate(items) if x.id==value.id),None)
        if existing is None: items.append(value)
        else: items[existing]=value
        self.save(c); return value.id

    def delete(self,kind: str,value: str,external_dependencies: bool=False) -> None:
        c=self.load()
        if kind=='country':
            item=c.country(value); dependencies=any(x.country_code==item.code for x in c.areas) or any(item.code in x.country_codes for x in c.keywords)
            field='countries'
        elif kind=='area':
            item=c.area(value); dependencies=any(x.parent_id==item.id for x in c.areas) or any(x.area_id==item.id for x in c.keywords)
            field='areas'
        else:
            item=c.industry(value); dependencies=any(x.industry_id==item.id for x in c.keywords); field='industries'
        if dependencies or external_dependencies: raise ValueError('Configuration dependencies exist; disable instead')
        setattr(c,field,[x for x in getattr(c,field) if x.id!=item.id]); self.save(c)

    def batch_areas(self,ids: list[str],*,enabled: bool | None=None,priority: int | None=None) -> None:
        c=self.load()
        for identity in ids:
            item=c.area(identity)
            if enabled is not None: item.enabled=enabled
            if priority is not None: item.priority=priority
        self.save(c)

    def import_areas(self,payload: list[dict]) -> int:
        if len(payload)>10000: raise ValueError('Import record limit')
        c=self.load(); added=0
        for row in payload:
            item=Area.model_validate(row); existing=next((x for x in c.areas if x.id==item.id),None)
            if existing:
                # Name variants are aliases, never silently reset user preferences/boundaries.
                existing.aliases=list(dict.fromkeys([*existing.aliases,item.name,*item.aliases]))
            else: c.areas.append(item); added+=1
        self.save(c); return added

    def keyword(self,payload: dict,*,replace: bool=False) -> None:
        c=self.load(); item=Keyword.model_validate(payload)
        key=lambda x:(x.industry_id,x.language,tuple(sorted(x.country_codes)),x.area_id,normal(x.text))
        old=next((x for x in c.keywords if key(x)==key(item)),None)
        if old and not replace: raise ValueError('Duplicate keyword; explicitly replace to edit')
        if old: c.keywords.remove(old)
        c.keywords.append(item); self.save(c)
