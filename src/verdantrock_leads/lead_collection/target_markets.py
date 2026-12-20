"""One set of business segments for discovery, qualification and the daily list."""
from datetime import date
import re
import unicodedata

LABELS = dict(mix='商品与工程混凝土', spun='管桩与离心制品', precast='预制构件与混凝土制品',
              cement='水泥与胶凝材料', mortar='砂浆与水泥基建材', project='专项工程应用')
# Retain existing IDs for evidence and explicit provenance; these are not independent customer groups.
NON_TARGETS = frozenset({'ggbfs_grinding_company','slag_powder_manufacturer','mineral_admixture_manufacturer',
                         'building_materials_supplier','construction_materials_distributor'})
EXCLUDED = re.compile(r'\b(?:equipment|machinery|concrete pump|steel fabric|steel wire|reinforcement|scaffolding|'
                      r'steel strand|formwork|clay brick|aluminium|asphalt|curing agent|distributor of|'
                      r'reseller|retailer|hardware store|cement lined steel|waterproof coating|sealant|'
                      r'paint|floor coating|concrete coating|carbon cure equipment|reinforcing bar)\b',re.I)
RULES = {
    'spun': r'\b(?:phc|spun|centrifugal|prestressed spun)(?: (?:high|strength|prestressed|concrete|pc))* (?:piles?|poles?)\b|管桩|离心电杆|离心制品|tiang konkrit berputar',
    'mix': r'\b(?:ready ?mix(?:ed)?(?: concrete)?|concrete batching plants?|batching plants?|'
           r'low carbon concrete|high performance concrete|self compacting concrete|concrete carbon cure|'
           r'ready to use concrete|site mixed concrete|konkrit siap (?:bancuh|campur)|beton siap pakai|uhpc|sy01b)\b|'
           r'^concrete$|商品混凝土|预拌混凝土|商混|搅拌站|自拌站|低碳混凝土|工程混凝土|高性能混凝土',
    'mortar': r'\b(?:dry ?mix(?:ed)? mortar|(?:repair|grouting|dry|premixed|cement) mortar|'
              r'(?:cementitious|cement) (?:non shrink |tile |repair )?(?:screed|grout|adhesive|plaster|render|board|sheet|panels?|bricks?|mortar)|'
              r'fib(?:re|er) (?:reinforced )?cement (?:flat )?(?:sheets?|boards?|panels?)|'
              r'autoclaved aerated concrete|aac blocks?|non shrink grout|render plaster|mortar kering)\b|'
              r'砂浆|灌浆料|水泥基|加气混凝土|纤维水泥|修补料',
    'precast': r'\b(?:pre ?cast (?:reinforced |prestressed |structural )?(?:concrete|wall|blocks?|elements?|piles?|panels?)|'
               r'concrete (?:products?|pipes?|sleepers?|u drains?|manholes?|beams?|panels?|slabs?|pavers?|kerbs?|culverts?|'
               r'masonry units?|bricks?|blocks?|tiles?|interlocking roofing tiles|wall panels?|square piles?)|'
               r'konkrit pratuang|beton pracetak|cr10[ab])\b|预制|方桩|轨枕|混凝土制品|混凝土管涵|铺路砖',
    'cement': r'\b(?:(?:white |ordinary )?(?:portland(?: (?:fly ash|slag|limestone|composite|pozzolana))?|'
              r'calcium aluminate|blended|composite|blastfurnace|pozzolanic|hydraulic|masonry|limestone|slag) cement|'
              r'cement (?:cem|type|manufactur\w*|plants?|mills?|grinding|works|industries)|cementitious binder|kilang simen|'
              r'low carbon cement|blended binder)\b|^cement$|水泥厂|水泥粉磨|复合胶凝材料|低碳水泥|^水泥$',
    'project': r'\b(?:mine backfill(?:ing)?|cement grouting|pressure grouting|soil stabili[sz]ation|'
               r'cement deep mixing|jet grouting|flowable fill|penstabilan tanah|cemented paste backfill)\b|'
               r'矿山充填|水泥注浆|地基固化|土壤固化|专项工程应用',
}
PATTERNS = {key:re.compile(expr,re.I) for key,expr in RULES.items()}


def segments(*values):
    found = set()
    for value in values:
        text = re.sub(r'[\s_‐‑–—/-]+',' ',unicodedata.normalize('NFKC',value or '')).strip()
        if not text or EXCLUDED.search(text):
            continue
        matches = {k for k,rx in PATTERNS.items() if rx.search(text)}
        if 'spun' in matches and not re.search(r'square|方桩|beam|slab|wall',text,re.I):
            matches.discard('precast')
        if 'mortar' in matches and 'aerated concrete' in text.lower():
            matches.discard('precast')
        if 'mix' in matches and 'ready' in text.lower() and 'mortar' in text.lower():
            matches.discard('mix')
        found.update(matches)
    return [key for key in LABELS if key in found]


def product_type(name):
    labels = dict(mix='商品混凝土',spun='管桩',precast='预制混凝土',cement='水泥',
                  mortar='砂浆与水泥基建材',project='专项工程应用')
    keys = segments(name)
    if not keys:
        return None
    if 'mix' in keys and re.search(r'low[\s-]+carbon concrete|低碳混凝土',name,re.I):
        return '低碳混凝土'
    return labels[keys[0]]


def certificate_status(expiry, day):
    try:
        end = date.fromisoformat(expiry or '')
    except (TypeError, ValueError):
        return 'unknown'
    return 'expired' if end < day else 'in_date'


def matches_industry(value, selected):
    if selected and selected.startswith('segment:'):
        return selected[8:] in segments(value)
    return value == selected
