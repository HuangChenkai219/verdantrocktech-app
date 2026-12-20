"""Validated, UI-independent YAML configuration."""
from pathlib import Path
from pydantic import BaseModel, Field, model_validator
import yaml


class Country(BaseModel):
    code: str = Field(pattern=r"^[A-Z]{2}$")
    iso3: str = Field(pattern=r"^[A-Z]{3}$")
    name: str


class Region(BaseModel):
    country_code: str
    name: str
    boundary_provider: str = "geoboundaries_gbopen"
    admin_level: str = Field(pattern=r"^ADM[0-5]$")
    boundary_names: list[str] = Field(min_length=1)


class Industry(BaseModel):
    id: str
    priority: str = Field(pattern=r"^P[123]$")
    group: str
    keywords: dict[str, list[str]]
    # Only for interpreting received records. Never send these as search queries.
    description_keywords: dict[str, list[str]] = Field(default_factory=dict)
    weak_keywords: dict[str, list[str]] = Field(default_factory=dict)
    exclude: dict[str, list[str]] = Field(default_factory=dict)
    taxonomy: list[str] = Field(default_factory=list)


class TaxonomyMapping(BaseModel):
    category: str
    role: str = Field(pattern=r"^(producer|distributor|contractor|retailer|unknown)$")
    industry_id: str | None = None
    strength: str = Field(default="broad", pattern=r"^(specific|broad)$")


class RoleRules(BaseModel):
    producer: dict[str, list[str]]
    distributor: dict[str, list[str]]
    contractor: dict[str, list[str]]
    retailer: dict[str, list[str]]


class App(BaseModel):
    database_url: str = "sqlite:///data/leads.sqlite3"
    log_dir: str = "logs"
    user_agent: str = "VerdantRockLeads/0.1 (business research)"
    request_timeout_seconds: int = Field(default=30, ge=5, le=120)


class SearchRules(BaseModel):
    max_records: int = Field(default=300, ge=1, le=100000)
    max_scan_records: int = Field(default=5000, ge=1, le=1000000)
    max_download_mb: int = Field(default=128, ge=1, le=4096)
    batch_size: int = Field(default=250, ge=1, le=10000)
    review_min_score: int = Field(default=40, ge=0, le=100)
    review_candidate_min_score: int = Field(default=25, ge=0, le=100)
    grid_size: int = Field(default=2, ge=1, le=8)
    @model_validator(mode="after")
    def limits(self):
        if self.max_scan_records < self.max_records:
            raise ValueError("max_scan_records must be >= max_records")
        return self


class Scoring(BaseModel):
    taxonomy_match: int = Field(ge=0, le=100)
    specific_name_match: int = Field(ge=0, le=100)
    description_match: int = Field(ge=0, le=100)
    source_confidence_bonus: int = Field(ge=0, le=100)
    corroboration_bonus: int = Field(ge=0, le=100)
    vague_name_cap: int = Field(ge=0, le=100)
    high_threshold: int = Field(ge=0, le=100)
    medium_threshold: int = Field(ge=0, le=100)
    weak_name_match: int = Field(default=20, ge=0, le=100)
    producer_role_bonus: int = Field(default=18, ge=0, le=100)
    distributor_role_bonus: int = Field(default=15, ge=0, le=100)
    contractor_penalty: int = Field(default=25, ge=0, le=100)
    retailer_penalty: int = Field(default=30, ge=0, le=100)
    specific_compound_bonus: int = Field(default=20, ge=0, le=100)
    broad_taxonomy_bonus: int = Field(default=10, ge=0, le=100)


class Config(BaseModel):
    app: App
    countries: list[Country]
    regions: list[Region]
    industries: list[Industry]
    search_rules: SearchRules
    scoring: Scoring
    taxonomy_map: list[TaxonomyMapping]
    roles: RoleRules
    provider_field_policies: dict[str, dict[str, list[str]]] | None = None

    def country(self, code: str) -> Country:
        return next(x for x in self.countries if x.code == code.upper())

    def region(self, country: str, name: str) -> Region:
        return next(x for x in self.regions if x.country_code == country.upper() and x.name.casefold() == name.casefold())


def load_config(directory: str | Path) -> Config:
    directory = Path(directory)
    def read(name: str):
        with (directory / f"{name}.yaml").open(encoding="utf-8") as stream:
            return yaml.safe_load(stream)
    return Config(app=read("app"), countries=read("countries"), regions=read("regions"),
                  industries=read("industries"), search_rules=read("search_rules"), scoring=read("scoring"),
                  taxonomy_map=read("taxonomy_map"), roles=read("roles"),
                  provider_field_policies=read("provider_field_policies") if
                  (directory / "provider_field_policies.yaml").exists() else None)
