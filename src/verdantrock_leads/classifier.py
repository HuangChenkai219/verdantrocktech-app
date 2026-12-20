"""Explainable v2 taxonomy, multilingual name, and business-role matching."""
import re
from .cleaning import affirmed_claim_clauses, contains_phrase
from .config import Industry, RoleRules, Scoring, TaxonomyMapping
from .models import MatchResult, PlaceRecord
from .scoring import score_evidence


def _hits(text: str, terms: dict[str, list[str]]) -> list[str]:
    return [f"{language}:{term}" for language, values in terms.items()
            for term in values if contains_phrase(text, term)]


def is_review_candidate(match: MatchResult, minimum: int) -> bool:
    if match.status not in ('matched','review'):
        return False
    return match.match_score >= minimum or (
        match.status=='review' and any(term.startswith('description:') for term in match.evidence))


def classify(record: PlaceRecord, industries: list[Industry], rules: Scoring,
             taxonomy_map: list[TaxonomyMapping] | None = None,
             roles: RoleRules | None = None) -> MatchResult:
    """Return strongest candidate and explicit evidence; never confirm existence or demand."""
    use_legacy_category_list = taxonomy_map is None
    taxonomy_map = taxonomy_map or []
    categories = {x for x in [record.basic_category, *record.taxonomy] if x}
    mappings = [item for item in taxonomy_map if item.category in categories]
    role_hits = {role: _hits(record.company_name, getattr(roles, role)) if roles else []
                 for role in ("producer", "distributor", "contractor", "retailer")}
    category_roles = {item.role for item in mappings}
    best = MatchResult(match_score=0, status="unmatched", decision_reason="no target evidence")
    excluded_evidence: list[str] = []
    claims = [c for c in affirmed_claim_clauses(record.description or "")
              if not re.search(r'\b(?:tiada|tidak|bukan|không)\b',c,re.I)]
    for industry in industries:
        strong_hits = _hits(record.company_name, industry.keywords)
        weak_hits = _hits(record.company_name, industry.weak_keywords)
        description_hits = list(dict.fromkeys(hit for clause in claims
            for terms in (industry.keywords,industry.description_keywords) for hit in _hits(clause,terms)))
        specific_categories = [item.category for item in mappings
                               if item.industry_id == industry.id and item.strength == "specific"]
        if use_legacy_category_list:
            specific_categories.extend(x for x in industry.taxonomy if x in categories)
        exclude_hits = _hits(record.company_name + " " + (record.description or ""), industry.exclude)
        if exclude_hits and (strong_hits or weak_hits or description_hits or specific_categories):
            excluded_evidence.extend(f"excluded:{industry.id}:{hit}" for hit in exclude_hits)
            continue
        broad_producer = any(item.role == "producer" and item.strength == "broad" for item in mappings)
        if not (strong_hits or weak_hits or description_hits or specific_categories):
            continue
        desired = "distributor" if industry.priority == "P3" else "producer"
        role = "unknown"
        if role_hits[desired]:
            role = desired
        elif role_hits["producer"]:
            role = "producer"
        elif role_hits["distributor"]:
            role = "distributor"
        elif role_hits["retailer"]:
            role = "retailer"
        elif role_hits["contractor"]:
            role = "contractor"
        elif any(item.role == desired for item in mappings):
            role = desired
        else:
            for fallback in ("producer", "distributor", "contractor", "retailer"):
                if fallback in category_roles:
                    role = fallback
                    break
        role_conflict = desired == "producer" and "contractor" in category_roles and bool(role_hits["producer"])
        compound = bool(weak_hits and role_hits["producer"] and
                        any(term in hit for hit in role_hits["producer"]
                            for term in ("plant", "factory", "kilang", "工厂", "厂")))
        score = score_evidence(rules, specific_taxonomy=bool(specific_categories),
                               broad_producer=broad_producer and bool(strong_hits or weak_hits),
                               strong_name=bool(strong_hits), weak_name=bool(weak_hits),
                               description_hit=bool(description_hits), role=role,
                               role_conflict=role_conflict, compound_product_plant=compound,
                               priority=industry.priority)
        evidence = ([f"taxonomy:{x}" for x in specific_categories] +
                    [f"name_strong:{x}" for x in strong_hits] +
                    [f"name_weak:{x}" for x in weak_hits] +
                    [f"description:{x}" for x in description_hits] +
                    [f"role_name:{x}" for x in role_hits.get(role, [])] +
                    [f"category_role:{x.role}:{x.category}" for x in mappings
                     if x.role in ("contractor", "retailer", "producer", "distributor")])
        if compound:
            evidence.append("compound:product_and_plant")
        if role_conflict:
            evidence.append("role_conflict:producer_name_vs_contractor_category")
        if score >= rules.high_threshold and (specific_categories or strong_hits) and (
                use_legacy_category_list or role == desired):
            status = "matched"
        elif score >= 25 or strong_hits or specific_categories or (description_hits and industry.priority in ('P1','P2')):
            status = "review"
        else:
            status = "unmatched"
        lead_priority = "P3" if role == "distributor" and industry.priority in ("P1", "P2") else industry.priority
        candidate = MatchResult(industry_category=industry.id, lead_priority=lead_priority,
                                match_score=score, status=status, evidence=evidence, role=role,
                                decision_reason=("strong industry evidence" if status == "matched" else
                                                 "plausible but incomplete or conflicting evidence"))
        if (candidate.status != 'unmatched',candidate.match_score) > (best.status != 'unmatched',best.match_score):
            best = candidate
    if best.status == "unmatched" and excluded_evidence:
        return MatchResult(status="excluded", match_score=0, evidence=excluded_evidence,
                           decision_reason="explicit negative industry keyword")
    return best
