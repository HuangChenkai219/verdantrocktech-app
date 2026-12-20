"""Versioned, explainable evidence scores for the lead discovery projection."""
from datetime import timedelta
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, field_validator, model_validator

from ..b2b_sources.models import SafeModel
from ..cleaning import affirmed_claim_clauses, contains_phrase
from .contracts import fingerprint

VALUE = dict(industry=30, products=25, operations=15, information=15, location=10, recency=5)
CONFIDENCE = dict(registration=25, industry=15, location=15, consistency=20,
                  website=10, provenance=10, current=5)
STATE = Literal['verified', 'source_claim', 'unknown', 'restricted', 'conflict', 'not_relevant']


class ScoringRules(SafeModel):
    version: str = Field(default='sg-lead-score.v1', pattern=r'^[a-z0-9][a-z0-9.-]{0,63}$')
    value_weights: dict[str, int] = Field(default_factory=lambda: VALUE.copy())
    confidence_weights: dict[str, int] = Field(default_factory=lambda: CONFIDENCE.copy())
    grade_thresholds: tuple[int, int] = (45, 70)
    review_threshold: int = Field(default=75, ge=0, le=100)
    freshness_days: int = Field(default=30, ge=1, le=365)
    industry_priority: dict[str, Literal['P1', 'P2', 'P3']] = Field(default_factory=dict)
    map_category_priority: dict[str, Literal['P1', 'P2', 'P3']] = Field(default_factory=dict)
    application_terms: tuple[str, ...] = ('ready mix concrete','ready mixed concrete','precast concrete','spun pile',
        'phc piles','concrete products','cement grinding','portland cement','dry mix mortar','fibre cement board',
        'jet grouting','soil stabilisation','mine backfill','混凝土','管桩','复合胶凝材料','水泥','砂浆','地基固化','矿山充填')

    @field_validator('application_terms')
    @classmethod
    def bounded_terms(cls, value):
        terms=tuple(dict.fromkeys(term.strip() for term in value if term.strip()))
        if len(value)>40 or any(len(term)>60 or not term.isprintable() for term in terms):
            raise ValueError('fusion_application_terms')
        return terms

    @model_validator(mode='after')
    def weights(self):
        for actual, reference in ((self.value_weights, VALUE), (self.confidence_weights, CONFIDENCE)):
            if actual.keys() != reference.keys() or sum(actual.values()) != 100 or min(actual.values()) < 0:
                raise ValueError('fusion_score_weights')
        low, high = self.grade_thresholds
        if not 0 < low < high <= 100:
            raise ValueError('fusion_score_thresholds')
        return self

    @property
    def revision(self):
        return f'{self.version}+{fingerprint(self.model_dump(mode="json"))[:12]}'


def load_rules(config_dir: Path) -> ScoringRules:
    path = config_dir / 'lead_fusion_scoring.yaml'
    return ScoringRules.model_validate(yaml.safe_load(path.read_text(encoding='utf-8'))) if path.is_file() else ScoringRules()


def supports_application(value: str, rules: ScoringRules) -> bool:
    terms = rules.application_terms
    if 'spun pile' in terms:
        terms += ('spun piles',)
    return any(contains_phrase(clause, term) for clause in affirmed_claim_clauses(value) for term in terms)


def _score(weights, signals, rules):
    dimensions = []
    for key, maximum in weights.items():
        state, fraction = signals.get(key, ('unknown', None))
        dimensions.append(dict(key=key, state=state, points=round(maximum*fraction) if fraction is not None else None,
                               maximum=maximum))
    score = sum(d['points'] for d in dimensions if d['points'] is not None)
    grade = 'high' if score >= rules.grade_thresholds[1] else 'medium' if score >= rules.grade_thresholds[0] else 'unestablished'
    return dict(score=score, maximum=100, grade=grade, ruleset=rules.revision, dimensions=dimensions,
                measured_weight=sum(d['maximum'] for d in dimensions if d['points'] is not None))


def assess(rules, *, priority, official, industry_observed, observed_at, now, location, consistent,
           conflict, website=False, products=False, operations=False, commercial_location=True):
    if priority:
        fraction = {'P1':1, 'P2':.7, 'P3':.45}[priority]
        industry = ('source_claim', fraction)
    else:
        industry = ('not_relevant', 0) if official and industry_observed else ('unknown', None)
    precise = location == 'verified_location'
    geography = ('verified',1) if precise else ('source_claim',.5) if location else ('unknown',None)
    days_current = bool(observed_at and now - timedelta(days=rules.freshness_days) <= observed_at <= now)
    known_recency = ('verified',1 if days_current else 0) if observed_at else ('unknown',None)
    consistency = ('conflict',0) if conflict else ('verified',1) if consistent else ('unknown',None)
    identity = ('conflict',0) if conflict else ('verified',1) if official else ('unknown',None)
    website_signal = ('verified',1) if website else ('unknown',None)
    value = _score(rules.value_weights, dict(industry=industry,
        products=('verified',1) if products else ('unknown',None),
        operations=('verified',1) if operations else ('unknown',None),
        information=('verified',(int(official)+int(website)+int(bool(location) and commercial_location))/3),
        location=geography if commercial_location else ('restricted',None), recency=known_recency), rules)
    confidence = _score(rules.confidence_weights, dict(registration=identity,
        industry=('source_claim',1) if industry_observed else ('unknown',None),
        location=geography, consistency=consistency, website=website_signal,
        provenance=('verified',1), current=known_recency), rules)
    return value, confidence
