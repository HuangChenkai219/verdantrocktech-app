"""Stable signatures for comparing rule versions and resuming scan jobs."""
import hashlib
import json
from .config import Config


# Bump when classification code changes so completed jobs never silently reuse old results.
RULE_ENGINE_VERSION = "task3.1"


def rule_hash(config: Config) -> str:
    payload = {
        "rule_engine_version": RULE_ENGINE_VERSION,
        "industries": [x.model_dump(mode="json") for x in config.industries],
        "scoring": config.scoring.model_dump(mode="json"),
        "taxonomy_map": [x.model_dump(mode="json") for x in config.taxonomy_map],
        "roles": config.roles.model_dump(mode="json"),
        "review_min_score": config.search_rules.review_min_score,
        "review_candidate_min_score": config.search_rules.review_candidate_min_score,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
