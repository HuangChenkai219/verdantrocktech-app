"""Small-area OSM via Overpass. Preserve element metadata and raw tag evidence."""
from pathlib import Path
import json
import re
import yaml
from pydantic import ValidationError
from .types import Candidate, SearchBatch, SearchRequest, ProviderError


def load_tags(path: Path | None = None) -> list[dict]:
    path = path or Path(__file__).resolve().parents[3] / "config/osm_tags.yaml"
    mappings = yaml.safe_load(path.read_text(encoding="utf-8"))
    for item in mappings:
        if not isinstance(item.get("selector"), dict) or not item.get("category"):
            raise ProviderError("osm_mapping_invalid")
        if any(not re.fullmatch(r"[a-zA-Z0-9_:]+", str(x))
               for pair in item["selector"].items() for x in pair):
            raise ProviderError("osm_mapping_invalid")
    return mappings


def overpass_query(bbox: tuple[float, float, float, float], timeout: int,
                   mappings: list[dict] | None = None) -> str:
    w, s, e, n = bbox
    selectors = []
    for item in mappings or load_tags():
        tags = "".join(f'[{json.dumps(k)}={json.dumps(v)}]' for k,v in item["selector"].items())
        selectors.append(f"nwr{tags}({s},{w},{n},{e});")
    return f"[out:json][timeout:{timeout}][maxsize:16777216];(" + "".join(selectors) + ");out meta center;"


SG_TARGETS = (
    ('concrete_products_manufacturer', re.compile(r'\b(?:precast|spun[- ]piles?|concrete[- ]piles?)\b', re.I)),
    ('concrete_manufacturer', re.compile(r'\b(?:ready[- ]?mix(?:ed)?|concrete)\b', re.I)),
    ('cement_manufacturer', re.compile(r'\bcement\b', re.I)),
    ('mineral_materials', re.compile(r'\b(?:fly[- ]ash|slag|silica[- ]fume|mineral admixtures?)\b', re.I)),
    ('building_materials_supplier', re.compile(r'\b(?:building[- ]materials|builders.?[- ]merchants?)\b', re.I)),
)


def sg_target_categories(tags, mappings):
    categories = [m['category'] for m in mappings if m['category'] != 'manufacturer'
                  and all(v in tags.get(k,'').split(';') for k,v in m['selector'].items())]
    if categories:
        return categories
    place_signal = (tags.get('man_made') == 'works' or tags.get('industrial') is not None
                    or tags.get('landuse') == 'industrial' or tags.get('office') == 'company'
                    or tags.get('shop') in {'building_materials','trade','hardware'} or tags.get('craft'))
    if not place_signal:
        return []
    identity = ' '.join(tags.get(key,'') for key in ('name','name:en','operator','product'))
    for category, pattern in SG_TARGETS:
        if pattern.search(identity):
            return [category]
    return []


def sg_coverage_levels(tags, mappings, keywords=()):
    """B measures broader industrial context. C independently adds target-specific signals to A."""
    strict_keys=('industrial','man_made','landuse','office','shop','craft')
    if any(key in tags for key in strict_keys) and sg_target_categories(tags,mappings):
        return 'ABC'
    broad = (bool(tags.get('industrial')) or tags.get('man_made')=='works'
             or tags.get('landuse')=='industrial' or tags.get('building') in {'industrial','factory','manufacture'}
             or tags.get('shop') in {'building_materials','trade'} or tags.get('craft')=='concrete')
    text=' '.join(tags.get(k,'') for k in ('name','name:en','operator','product','industrial','craft','trade'))
    text=text.replace('_',' ').casefold()
    related = (any(pattern.search(text) for _,pattern in SG_TARGETS)
               or re.search(r'\b(?:rmc|ggbs|ggbfs|pre-?cast|phc piles?|cementitious|supplementary cementitious materials|'
                            r'grinding (?:plant|mill|station)|slag grinding|ball mill|vertical roller mill)\b'
                            r'|混凝土|预制构件|管桩|粉磨|矿粉|水泥|掺合料',text)
               or any(k in text for k in keywords))
    return ('B' if broad else '')+('C' if related else '')


def adapt_osm(raw: dict, country_code: str, region: str,
              mappings: list[dict] | None = None, *, sg_target_review=False) -> Candidate:
    tags = raw.get("tags") or {}
    kind, element_id = raw.get("type"), raw.get("id")
    if kind not in {"node", "way", "relation"} or not isinstance(element_id, int):
        raise ProviderError("osm_element_invalid")
    center = raw if kind == "node" else raw.get("center") or {}
    mappings = mappings or load_tags()
    categories = sg_target_categories(tags,mappings) if sg_target_review else [
        item['category'] for item in mappings
        if all(v in str(tags.get(k,'')).split(';') for k,v in item['selector'].items())]
    name = tags.get("name") or tags.get("name:en") or tags.get("name:ms") or tags.get("operator")
    address = " ".join(str(tags[k]) for k in ("addr:housenumber", "addr:street", "addr:postcode", "addr:city") if tags.get(k)) or None
    return Candidate(source_provider="osm", source_record_id=f"{kind}/{element_id}",
        source_version=str(raw.get("version", "unknown")), source_license="ODbL-1.0",
        source_url=f"https://www.openstreetmap.org/{kind}/{element_id}", country_code=country_code, region=region,
        company_name=name, address=address, latitude=center.get("lat"), longitude=center.get("lon"),
        website=tags.get("website") or tags.get("contact:website"), phone=tags.get("phone") or tags.get("contact:phone"),
        email=tags.get("email") or tags.get("contact:email"), basic_category=categories[0] if categories else None,
        taxonomy=list(dict.fromkeys(categories)), description=tags.get("description"),
        metadata={"tags":tags, "timestamp":raw.get("timestamp"), "changeset":raw.get("changeset"),
                  "coordinate_kind":"node" if kind == "node" else "bbox_center", "field_evidence":"OSM tags",
                  "attribution":"© OpenStreetMap contributors", "license_url":"https://www.openstreetmap.org/copyright"})


class OSMSource:
    def __init__(self, transport, options: dict | None = None):
        self.transport, self.options = transport, options or {}

    def search(self, request: SearchRequest) -> SearchBatch:
        if self.options.get('mode','online') == 'local':
            from .osm_local import LocalOSMSource
            source = LocalOSMSource(options=self.options)
            result = source.search(request)
            self.statistics = source.statistics
            return result
        if self.options.get('mode','online') != 'online':
            raise ProviderError('adapter_configuration_error')
        w, s, e, n = request.bbox
        if (e - w) * (n - s) > self.options.get("max_bbox_degrees2", 0.10):
            raise ProviderError("osm_area_limit")
        endpoint = self.options.get("endpoint", "https://overpass.private.coffee/api/interpreter")
        if self.options.get('online_policy'):
            from .reliability import OnlinePolicy, choose_endpoint
            policy = OnlinePolicy.model_validate(self.options['online_policy'])
            endpoint = choose_endpoint(policy)
            self.transport.retry_policy = policy
        if not endpoint.startswith("https://"):
            raise ProviderError("insecure_endpoint")
        mappings = load_tags(Path(self.options["tag_config"]) if self.options.get("tag_config") else None)
        query = overpass_query(request.bbox, min(self.options.get("query_timeout", 25), 25), mappings)
        response = self.transport.request("POST", endpoint, operation="search", sku="overpass", cost=0, data={"data":query})
        if response.get("remark") or not isinstance(response.get("elements"), list):
            raise ProviderError("overpass_incomplete_response")
        batch = SearchBatch(returned=len(response["elements"]), queries=1,
                            scope="osm_selected_tags_rectangle", source_version=(response.get("osm3s") or {}).get("timestamp_osm_base", "live"))
        seen = set()
        for raw in response["elements"][:request.max_records]:
            try:
                candidate = adapt_osm(raw, request.country_code, request.region, mappings)
            except (ProviderError, ValidationError, TypeError, AttributeError):
                batch.invalid += 1
                continue
            if candidate.source_record_id not in seen:
                seen.add(candidate.source_record_id)
                batch.candidates.append(candidate)
        batch.truncated = batch.returned > request.max_records
        batch.exhaustive = not batch.truncated  # only selected tags in rectangle, never all businesses
        return batch
