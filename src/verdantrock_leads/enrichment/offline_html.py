"""Parse supplied HTML bytes into unpublished claims. No fetch or persistence entry point."""

from __future__ import annotations

import codecs
from dataclasses import dataclass, field, replace
from hashlib import sha256
import json
import platform
import re
from urllib.parse import urljoin, urlsplit

from .contacts import ContactParse, extract_contacts
from .extractor import Page, _Parser
from .http import validate_url


MAX_HTML_BYTES = 1_048_576
MAX_JSONLD_CHARS = 50_000
RULESET = 'offline-enrichment-html.v2'
COMPONENT_VERSION = f'{platform.python_implementation()} {platform.python_version()} html.parser'
_ENCODINGS = {'utf-8', 'utf-8-sig', 'utf-16', 'utf-16-le', 'utf-16-be', 'cp1252',
              'iso8859-1', 'gb18030', 'big5', 'shift_jis', 'euc_kr'}
_HIDDEN = {'style', 'noscript', 'iframe', 'svg', 'form', 'template', 'textarea', 'object'}
_TYPES = {'Organization', 'LocalBusiness', 'Corporation'}
_DESCEND = ('@graph', 'mainEntity', 'publisher', 'itemListElement', 'item', 'itemOffered')
_CONTACT_ROLES = {'office', 'switchboard', 'sales', 'support', 'customer service', 'general inquiries'}
_META = {'description': 'description', 'og:description': 'description', 'og:site_name': 'company_name',
         'og:url': 'website', 'og:title': 'page_title'}
_ORG = {'name': 'company_name', 'legalName': 'legal_name', 'url': 'website', 'description': 'description'}
_ADDRESS = {'streetAddress': 'address', 'addressLocality': 'city',
            'addressRegion': 'region', 'addressCountry': 'country_code'}
_BLOCKS = frozenset({'p', 'div', 'li', 'address', 'br', 'section', 'article', 'h1', 'h2',
                     'h3', 'h4', 'h5', 'h6', 'figcaption', 'tr', 'td', 'th', 'q', 'blockquote'})


@dataclass(frozen=True)
class TextBlock:
    text: str
    locator: str
    heading: bool = False
    quoted: bool = False
    introduction: tuple[str, str] | None = None
    contact_links: tuple[tuple[str, str], ...] = ()
    container: tuple[int, ...] = ()


@dataclass(frozen=True)
class TableRow:
    cells: tuple[str, ...]
    locator: str
    header: bool
    table: int


@dataclass(frozen=True)
class StructuredProduct:
    observation: Observation
    actors: tuple[tuple[str, str, str | None], ...]
    has_actor_reference: bool


@dataclass(frozen=True)
class Observation:
    """Ephemeral extraction metadata for the existing Proposal.notes field."""

    field: str
    value: str
    source_url: str
    page_id: str
    content_sha256: str
    method: str
    locator: str
    ruleset: str = RULESET

    def proposal_notes(self) -> str:
        return json.dumps(dict(claim='unverified_page_observation', page_id=self.page_id,
                               content_sha256=self.content_sha256, method=self.method, locator=self.locator,
                               ruleset=self.ruleset, component_version=COMPONENT_VERSION), ensure_ascii=False)


@dataclass(frozen=True)
class OfflineResult:
    page: Page
    status: str
    issues: tuple[str, ...]
    observations: tuple[Observation, ...] = ()
    encoding: str | None = None
    blocks: tuple[TextBlock, ...] = ()
    rows: tuple[TableRow, ...] = ()
    products: tuple[StructuredProduct, ...] = ()
    content_sha256: str = ''
    page_id: str = ''
    # Parser diagnostics only. Rejected values must never become proposals or logs.
    contact_parses: tuple[ContactParse, ...] = field(default=(), repr=False)

    def field_status(self, field: str) -> str:
        distinct = {item.value for item in self.observations if item.field == field}
        if len(distinct) > 1:
            return 'multiple_values'
        if distinct:
            return 'observed'
        return 'not_evaluated' if self.status == 'rejected' else 'unknown'


def _unique_json_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('jsonld_duplicate_key')
        result[key] = value
    return result


def _invalid_constant(_value):
    raise ValueError('jsonld_nonstandard_constant')


def _types(node):
    value = node.get('@type')
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return set()
    return {x.removeprefix('https://schema.org/').removeprefix('http://schema.org/')
            for x in value if isinstance(x, str)}


class _OfflineParser(_Parser):
    """Reuse the current semantic link and labeled telephone rules with bounded claims."""

    def __init__(self, url, page_id, digest, country):
        super().__init__(url)
        self.host = urlsplit(url).hostname
        self.page_id, self.digest, self.country = page_id, digest, country
        self.issues = set()
        self.observations = []
        self.contact_parses = []
        self.ignored = []
        self.script_count = 0
        self.jsonld_root = ''
        self.title_pos = None
        self.link_pos = None
        self.link_locations = []
        self.blocks = []
        self.rows = []
        self.products = []
        self.block_text = []
        self.block_links = []
        self.block_pos = ''
        self.heading = False
        self.quotes = []
        self.captions = 0
        self.table_counter = 0
        self.tables = []
        self.invalid_tables = set()
        self.sections = []
        self.section_counter = 0
        self.row = None
        self.cell = None

    def _flush_block(self):
        text = ' '.join(''.join(self.block_text).split())
        if self.cell is not None:
            self.cell.append(text)
        elif (text or self.block_links) and len(text) <= 2048 and len(self.blocks) < 500:
            self.blocks.append(TextBlock(text, self.block_pos, self.heading, bool(self.quotes or self.captions),
                                         self.quotes[-1] if self.quotes else None,
                                         tuple(self.block_links), tuple(section[1] for section in self.sections)))
        elif text or self.block_links:
            self.issues.add('attribution_block_limit')
        self.block_text.clear()
        self.block_links.clear()
        self.block_pos = ''

    def _block_start(self, tag, attrs):
        if tag in _BLOCKS or tag == 'table':
            self._flush_block()
        if tag in {'q', 'blockquote'}:
            previous = self.blocks[-1] if self.blocks and not self.quotes else None
            if previous and previous.container != tuple(section[1] for section in self.sections):
                previous = None
            self.quotes.append((previous.text, previous.locator) if previous else None)
        if tag == 'figcaption':
            self.captions += 1
        if tag in {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}:
            self.heading = True
        if tag == 'table':
            self.table_counter += 1
            if self.tables:
                self.invalid_tables.update((*self.tables, self.table_counter))
            self.tables.append(self.table_counter)
        if tag in {'section', 'article'}:
            self.section_counter += 1
            self.sections.append((tag, self.section_counter))
        if tag == 'tr' and self.tables:
            self.row = ([], self._position('table row'), [])
        if tag in {'td', 'th'} and self.row is not None:
            if any(key in {'colspan', 'rowspan'} and value.strip() not in {'', '1'} for key, value in attrs.items()):
                self.invalid_tables.add(self.tables[-1])
            self.cell = []
            self.row[2].append(tag == 'th')

    def _block_end(self, tag):
        if tag in _BLOCKS or tag == 'table':
            self._flush_block()
        if tag in {'q', 'blockquote'} and self.quotes:
            self.quotes.pop()
        if tag == 'figcaption' and self.captions:
            self.captions -= 1
        if tag in {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}:
            self.heading = False
        if self.sections and tag == self.sections[-1][0]:
            self.sections.pop()
        if tag in {'td', 'th'} and self.row is not None and self.cell is not None:
            self.row[0].append(' '.join(part for part in self.cell if part))
            self.cell = None
        if tag == 'tr' and self.row is not None and self.tables:
            values, location, headers = self.row
            if len(self.rows) < 100 and values and len(values) == len(headers) and all(len(value) <= 300 for value in values):
                self.rows.append(TableRow(tuple(values), location, all(headers), self.tables[-1]))
            else:
                self.issues.add('attribution_table_limit')
            self.row = None
            self.cell = None
        if tag == 'table' and self.tables:
            self.tables.pop()
            self.row = None
            self.cell = None

    def _position(self, selector):
        line, col = self.getpos()
        return f'{selector} at {line}:{col + 1}'

    def _record(self, field, value, method, locator):
        if not isinstance(value, str):
            return None
        value = ' '.join(value.split()).strip()[:1000]
        if not value or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in value):
            return None
        if field == 'website':
            try:
                value = validate_url(urljoin(self.page.url, value))
            except ValueError:
                return None
            if urlsplit(value).hostname != self.host:
                return None
        if len(self.observations) >= 256:
            self.issues.add('observation_limit')
            return None
        self.observations.append(Observation(field, value, self.page.url, self.page_id, self.digest, method, locator))
        return value

    def _contact_observations(self, fragment, locator, method):
        def remember(item):
            if len(self.contact_parses) >= 256:
                self.issues.add('contact_parse_limit')
                return
            self.contact_parses.append(replace(item, page_id=self.page_id,
                                               content_sha256=self.digest, method=method, locator=locator))

        values = extract_contacts(fragment, self.host, self.country, on_parse=remember)
        for key in ('email', 'phone'):
            for value in values[key]:
                self._record(key, value, method, locator)

    def handle_starttag(self, tag, attrs):
        if tag in _HIDDEN:
            self.ignored.append(tag)
            return
        if self.ignored:
            return
        fields = {k: v or '' for k, v in attrs}
        if not self.hidden and not self.in_title:
            self._block_start(tag, fields)
        if tag == 'meta':
            kind = (fields.get('property') or fields.get('name') or '').lower()
            if kind in _META:
                self._record(_META[kind], fields.get('content'), 'html_meta', self._position(f'meta[{kind}]@content'))
        if tag == 'title' and self.title_pos is None:
            self.title_pos = self._position('title')
        if tag == 'a' and not self.hidden:
            self.link_pos = self._position('a[href]')
            if not fields.get('href'):
                return
        count = len(self.page.contact_links)
        super().handle_starttag(tag, list(fields.items()))
        if len(self.page.contact_links) > count:
            self.link_locations.append(self.link_pos)
            self.block_links.extend((link, self.link_pos) for link in self.page.contact_links[count:])
            self.block_pos = self.block_pos or self.link_pos
        if tag == 'script' and self.jsonld:
            self.script_count += 1
            if self.script_count > 20 or fields.get('src'):
                self.issues.add('jsonld_limit' if self.script_count > 20 else 'external_jsonld_ignored')
                self.jsonld = False
            else:
                self.jsonld_root = self._position(f'JSON-LD script {self.script_count}')

    def handle_data(self, data):
        if not self.ignored:
            super().handle_data(data)
            if not self.hidden and not self.in_title and (data.strip() or self.block_text):
                self.block_pos = self.block_pos or self._position('visible text')
                self.block_text.append(data)

    def handle_endtag(self, tag):
        if self.ignored:
            if tag == self.ignored[-1]:
                self.ignored.pop()
            return
        if tag in _HIDDEN:
            return
        if tag == 'script' and self.jsonld:
            self._structured(''.join(self.script))
            self.jsonld = False  # Skip the legacy flat JSON-LD branch for this entry only.
        count = len(self.page.contact_links)
        super().handle_endtag(tag)
        if len(self.page.contact_links) > count:
            self.link_locations.append(self.link_pos or self._position('a[href]'))
            self.block_links.extend((link, self.link_locations[-1]) for link in self.page.contact_links[count:])
            self.block_pos = self.block_pos or self.link_pos or self._position('a[href]')
        if not self.hidden and not self.in_title:
            self._block_end(tag)

    def _structured(self, raw):
        if len(raw) > MAX_JSONLD_CHARS:
            self.issues.add('jsonld_limit')
            return
        try:
            root = json.loads(raw, object_pairs_hook=_unique_json_pairs, parse_constant=_invalid_constant)
        except RecursionError:
            self.issues.add('jsonld_limit')
            return
        except ValueError:
            self.issues.add('jsonld_invalid')
            return
        if not isinstance(root, (dict, list)):
            self.issues.add('jsonld_invalid')
            return
        pending = [(root, '', 0)]
        visited = 0
        while pending:
            node, path, depth = pending.pop()
            visited += 1
            if visited > 200:
                self.issues.add('jsonld_limit')
                return
            if depth > 12:
                self.issues.add('jsonld_limit')
                continue
            if isinstance(node, list):
                if len(node) > 200:
                    self.issues.add('jsonld_limit')
                pending.extend((item, f'{path}/{i}', depth + 1) for i, item in reversed(list(enumerate(node[:200]))))
            elif isinstance(node, dict):
                kinds = _types(node)
                if 'Person' in kinds:
                    continue
                if kinds & _TYPES:
                    if len(self.page.organizations) >= 20:
                        self.issues.add('jsonld_limit')
                        return
                    self._organization(node, self.jsonld_root + ' $' + path)
                if kinds & {'Product', 'Service'}:
                    if self._record('products', node.get('name'), 'jsonld', f'{self.jsonld_root} ${path}/name'):
                        actors = []
                        offers = node.get('offers')
                        seller = offers.get('seller') if isinstance(offers, dict) else None
                        refs = {'manufactures': node.get('manufacturer'), 'supplies': node.get('provider') or seller}
                        for relation, actor in refs.items():
                            if isinstance(actor, dict) and 'Person' not in _types(actor):
                                name = actor.get('legalName') or actor.get('name')
                                address = actor.get('address')
                                jurisdiction = address.get('addressCountry') if isinstance(address, dict) else None
                                if isinstance(name, str) and name.strip():
                                    actors.append((relation, ' '.join(name.split())[:300],
                                                   jurisdiction if isinstance(jurisdiction, str) else None))
                        self.products.append(StructuredProduct(self.observations[-1], tuple(actors),
                                                               any(value is not None for value in refs.values())))
                pending.extend((node[key], f'{path}/{key}', depth + 1) for key in reversed(_DESCEND) if key in node)

    def _organization(self, node, path):
        org = {}
        for key, field in _ORG.items():
            if value := self._record(field, node.get(key), 'jsonld', f'{path}/{key}'):
                org[key] = value
        address = node.get('address')
        if isinstance(address, dict):
            projected = {key: value for key, field in _ADDRESS.items() if (
                value := self._record(field, address.get(key), 'jsonld', f'{path}/address/{key}'))}
            if projected:
                org['address'] = projected
        elif value := self._record('address', address, 'jsonld', f'{path}/address'):
            org['address'] = value
        self.page.organizations.append(org)
        self._organization_contacts(node, path)
        points = node.get('contactPoint')
        if isinstance(points, dict):
            points = [points]
            locators = [f'{path}/contactPoint']
        elif isinstance(points, list):
            locators = [f'{path}/contactPoint/{i}' for i in range(min(len(points), 20))]
            if len(points) > 20:
                self.issues.add('jsonld_limit')
        else:
            return
        for point, locator in zip(points, locators):
            if isinstance(point, dict) and 'Person' not in _types(point) and (
                    str(point.get('contactType', '')).strip().casefold() in _CONTACT_ROLES):
                self._organization_contacts(point, locator)

    def _organization_contacts(self, node, path):
        for key in ('email', 'telephone'):
            if isinstance(node.get(key), str):
                fragment = Page(self.page.url, organizations=[{key: node[key]}])
                self._contact_observations(fragment, f'{path}/{key}', 'jsonld')

    def finish(self):
        self.close()
        self._flush_block()
        if self.jsonld:
            self.issues.add('jsonld_incomplete')
        self.page.title = re.sub(r'\s+', ' ', ' '.join(self.titles)).strip()[:500]
        self.page.text = re.sub(r'[ \t]+', ' ', ' '.join(self.parts)).strip()[:100000]
        if self.page.title:
            self._record('page_title', self.page.title, 'html_title', self.title_pos or 'title')
        lines = self.page.text.splitlines()
        if len(lines) > 500:
            self.issues.add('contact_text_limit')
        for i, line in enumerate(lines[:500], 1):
            if '@' in line or any(char.isdecimal() for char in line):
                if len(line) > 2048:
                    self.issues.add('contact_text_limit')
                    continue
                self._contact_observations(Page(self.page.url, text=line), f'visible_text/line/{i}', 'html_text')
        for link, locator in zip(self.page.contact_links, self.link_locations, strict=True):
            self._contact_observations(Page(self.page.url, contact_links=[link]),
                                       locator, 'html_contact_link')
        # Preserve the existing limit of five distinct contacts per field and avoid retaining rejected links.
        accepted = {kind: sorted({item.value for item in self.observations if item.field == kind})[:5]
                    for kind in ('email', 'phone')}
        self.observations = [item for item in self.observations
                             if item.field not in accepted or item.value in accepted[item.field]]
        self.page.contact_links = [f'{scheme}:{value}' for field, scheme in [('email','mailto'), ('phone','tel')]
                                   for value in accepted[field]]


def parse_offline_html(url: str, body: bytes, *, country: str, page_id: str = '',
                       encoding: str | None = None) -> OfflineResult:
    """Decode declared bytes strictly, then produce unverified candidates and their locators."""
    url = validate_url(url)
    if not isinstance(body, bytes):
        raise TypeError('html_bytes_required')
    if not isinstance(page_id, str) or len(page_id) > 120:
        raise ValueError('invalid_page_id')
    if len(body) > MAX_HTML_BYTES:
        return OfflineResult(Page(url), 'rejected', ('html_too_large',))
    if not body:
        return OfflineResult(Page(url), 'empty', ('empty_html',))
    if encoding is None:
        encoding = 'utf-16' if body.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)) else 'utf-8-sig'
    try:
        codec = codecs.lookup(encoding).name
    except LookupError:
        codec = None
    if codec not in _ENCODINGS:
        return OfflineResult(Page(url), 'rejected', ('encoding_not_supported',))
    try:
        text = body.decode(codec, errors='strict')
    except UnicodeError:
        return OfflineResult(Page(url), 'rejected', ('decode_failed',), encoding=codec)
    if not text.strip():
        return OfflineResult(Page(url), 'empty', ('empty_html',), encoding=codec)
    parser = _OfflineParser(url, page_id, sha256(body).hexdigest(), country)
    parser.feed(text)
    parser.finish()
    status = 'partial' if parser.issues else 'parsed'
    return OfflineResult(parser.page, status, tuple(sorted(parser.issues)), tuple(parser.observations), codec,
                         tuple(parser.blocks), tuple(row for row in parser.rows if row.table not in parser.invalid_tables),
                         tuple(parser.products), parser.digest, page_id, tuple(parser.contact_parses))
