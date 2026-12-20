"""Local PPS entries in CIDB registers. Product history and rights expiry are distinct."""
from collections import Counter
from datetime import datetime
from threading import Lock
import re

from ..cleaning import normalize_match_text, normalize_name
from ..enrichment.contacts import parse_email
from .contracts import stable_id
from .myhijau import phone
from .target_markets import product_type, segments, certificate_status

BOOK = 'https://www.cidb.gov.my/wp-content/uploads/2026/06/CIDB-Bahan-Binaan-2025_pagesHR.pdf'
PREVIOUS_BOOK = 'https://www.cidb.gov.my/wp-content/uploads/2025/03/CIDB-Daftar-Bahan-Binaan-2024_06.03.25-1-compressed.pdf'
PREVIOUS_SECTIONS = ((38,40,'CEMENT'), (99,100,'FIBRE CEMENT FLAT SHEET'),
                     (121,123,'INDUSTRIALISED BUILDING SYSTEM'), (222,223,'PRECAST CONCRETE'), (227,240,'READY MIX CONCRETE'))
PDF_LOCK = Lock()
SECTIONS = ((107,116,'CEMENT'), (157,158,'FIBRE CEMENT FLAT SHEET'), (188,215,'INDUSTRIALISED BUILDING SYSTEM'),
            (360,371,'PRECAST CONCRETE PILES'), (376,458,'READY MIX CONCRETE'))


def layout(tp):
    """Restore print order. PDF stores labels and values from both columns together."""
    import ctypes
    from pypdfium2 import raw
    columns = [[], []]
    x, y = ctypes.c_double(), ctypes.c_double()
    for i in range(tp.count_chars()):
        ch = chr(raw.FPDFText_GetUnicode(tp, i))
        if ch in '\r\n\x00' or not raw.FPDFText_GetCharOrigin(tp, i, x, y):
            continue
        if 43 < y.value < 775 and 29 <= x.value < 569:
            side = int(x.value >= 298)
            columns[side].append((-y.value, x.value - 268.5 * side, ch))
    for column in columns:
        lines = []
        for y, x, c in sorted(column):
            if not lines or y - lines[-1][0] > 2.4:
                lines.append((y, []))
            lines[-1][1].append((x, c))
        for y, cells in lines:
            groups = []
            for x, c in sorted(cells, key=lambda v: v[0]):
                if not groups or x - groups[-1][-1][0] > 12:
                    groups.append([])
                groups[-1].append((x,c))
            for group in groups:
                text = ' '.join(''.join(ch for _, ch in group).split())
                if text:
                    yield round(group[0][0]), text


def pages(body, update, edition=2025):
    import pypdfium2 as pdf
    with PDF_LOCK:
        doc = pdf.PdfDocument(body)
        try:
            if len(doc) != {2025:532,2024:312}[edition]:
                raise ValueError('edition_changed')
            count = 0
            for first, last, title in (PREVIOUS_SECTIONS if edition==2024 else SECTIONS):
                for i in range(first, last + 1):
                    pg = doc[i]
                    tp = pg.get_textpage()
                    try:
                        text = ' '.join(tp.get_text_bounded().upper().split())
                        if (('TEMPATAN IMPORT ' if edition==2025 else '') + title) not in text:
                            raise ValueError('section_changed')
                        cells = list(layout(tp))
                    finally:
                        tp.close()
                        pg.close()
                    count += 1
                    if count % 8 == 0:
                        update('reading', count)
                    yield i, cells
        finally:
            doc.close()


def as_date(text):
    return datetime.strptime(text.strip(), '%d/%m/%Y').date()


def records(pages, edition=2025):
    # A PPS may continue into another column or page. A new numbered manufacturer
    # resets the address and both contacts. A new address resets those contacts too.
    name = address = tel = email = field = ''
    card = None
    last = None
    for page, cells in pages:
        if last is None or page != last + 1:
            if card:
                yield card
            card = None
            name = address = tel = email = field = ''
        last = page
        for x, text in cells:
            header = re.match(r'^(\d{1,3})\.\s*(.*)$', text) if x < (50 if edition==2024 else 41) else None
            add = re.match(r'Add[.]*\s*:\s*(.*)', text, re.I) if x < (50 if edition==2024 else 45) else None
            pps = re.match(r'PPS\s*NO[.: ]*(.*)', text, re.I)
            if header or add or pps:
                if card:
                    yield card
                card = None
                if header:
                    name = header[2]
                    address = tel = email = ''
                    field = 'name'
                elif add:
                    address = add[1]
                    tel = email = ''
                    field = 'address'
                else:
                    card = dict(name=name.strip(), address=address.strip(), tel=tel, email=email,
                                page=page, edition=edition, pps=pps[1], products=[], start='', expiry='', certs=[], manufacturers=[])
                    field = 'pps'
                continue
            if card is None:
                if re.match(r'^Tel\s*:', text, re.I):
                    tel = text.split(':',1)[1]
                    field = 'phone'
                elif re.match(r'^E-?mail\b', text, re.I):
                    email = re.sub(r'^E-?mail[ :]*', '', text, flags=re.I)
                    field = 'email'
                elif field == 'name':
                    name += ' '+text
                elif field == 'address':
                    address += ' '+text
                elif field in ('phone','email'):
                    if x < 155:
                        tel += text
                    else:
                        email += text
                continue
            if re.match('Start date|Expired date', text, re.I):
                for label, val in re.findall(r'(Start|Expired) date:\s*(\d+/\d+/\d+)', text, re.I):
                    card['start' if label.lower() == 'start' else 'expiry'] = val
                field = ''
            elif text.lower().startswith('product name:'):
                card['products'].append(text.split(':', 1)[1])
                field = 'product'
            elif x < 150 and re.match(r"manufacturer(?:'s)? id\s*:", text, re.I):
                card['manufacturers'].append(re.split(r'\s*MS EN \d',text.split(':',1)[1])[0].strip())
                field = 'manufacturer'
            elif text.lower().startswith(('brand:', 'certification body:')):
                field = ''
            elif field == 'manufacturer' and x < 150:
                card['manufacturers'][-1] += ' '+re.split(r'\s*MS EN \d', text)[0].strip()
            elif text.upper().startswith('CERT NO'):
                field = 'cert'
            elif field == 'pps':
                card['pps'] += text
            elif field == 'product':
                card['products'][-1] += ' '+text
            elif field == 'cert' and x >= 155:
                card['certs'].append(text)
    if card:
        yield card


def project(row, day, counts):
    try:
        expiry = as_date(row['expiry']).isoformat()
    except ValueError:
        expiry = ''
    status = certificate_status(expiry,day)
    if status == 'unknown':
        counts['unknown_dates'] += 1
    elif status == 'expired':
        counts['expired'] += 1
    number = re.sub(r'^NO[:.]?', '', re.sub(r'\s+', '', row['pps']).upper())
    # Overseas entries are marked 2; a local register number is not a validity test.
    if not number.startswith('1'):
        counts['non_local_or_unknown'] += 1
        return
    choices = [(product_type(p.strip()), p.strip()) for p in row['products']]
    products = [(kind, p) for kind, p in choices if kind and len(p) < 220]
    if not products:
        counts['other_product'] += 1
        return
    category, product = min(products, key=lambda pair: pair[0] != '管桩')
    name, address = row['name'], row['address']
    # The older print layout floats ordinal suffixes from the street up into the name.
    name = re.sub(r'(?i)(\b(?:BHD|BERHAD)\.?)\s+(?:st|nd|rd|th|\(\s*[^()]*\bPLANT\s*\))$',r'\1',name).strip()
    key = normalize_name(normalize_match_text(name))
    if any(normalize_name(normalize_match_text(maker)) != key for maker in row['manufacturers']):
        counts['ambiguous_manufacturer'] += 1
        return
    if not key or not address.strip(' -.,'):
        counts['incomplete'] += 1
        return
    numbers = re.split(r'[/,;]|(?:ext|fax)\b', row['tel'], flags=re.I)
    tel = next((v for part in numbers if (v:=phone(part.strip(' ()')))), '')
    email = parse_email(re.sub(r'\s+', '', row['email'])).normalized or ''
    if email.lower().endswith('cidb.gov.my'):
        email = ''
    if tel in ('+60362067000', '+60355673300'):
        tel = ''
    if not (tel or email):
        counts['no_contact'] += 1
        return
    url = (PREVIOUS_BOOK if row.get('edition')==2024 else BOOK)+'#page='+str(row['page']+1)
    return dict(enterprise_id=stable_id('MY','company',key), country_code='MY', name=name,
                address=address, address_type='企业登记联系地址', company_type=category,
                product=product, phone=tel, email=email, source=url, expiry=expiry, certificate_status=status,
                segments=segments(*(p for _,p in products)),
                cidb=dict(pps=number, source=url, product=product, expiry=expiry, address=address,
                          certificates=row['certs'][:30]))


def parse_pages(pages, day, edition=2025):
    counts = Counter(entries=0, expired=0, products=0)
    people = {}
    sections = {}
    sections_plan = PREVIOUS_SECTIONS if edition==2024 else SECTIONS
    for card in records(pages,edition):
        section = next((title for first,last,title in sections_plan if first<=card['page']<=last),'Other')
        group = sections.setdefault(section,dict(records=0,eligible=0))
        group['records'] += 1
        counts['entries'] += 1
        counts['products'] += len(card['products'])
        row = project(card, day, counts)
        if row:
            group['eligible'] += 1
            people.setdefault(row['enterprise_id'], []).append(row)
    rows = []
    for matches in people.values():
        best = max(matches, key=lambda r:(bool(r['phone'])+bool(r['email']), r['company_type']=='管桩', r['expiry']))
        proofs = [r['cidb'].copy() for r in matches]
        best['segments'] = sorted({key for r in matches for key in r['segments']})
        for field in ('phone','email'):
            if not best[field]:
                other = next((r for r in matches if r[field]),None)
                if other:
                    best[field] = other[field]
                    best.setdefault('field_sources',{})[field]=other['source']
        best['cidb'].update(count=len({p['pps'] for p in proofs}), evidence=proofs,
                            active=len({p['pps'] for p in proofs if certificate_status(p['expiry'],day)=='in_date'}))
        rows.append(best)
    counts['eligible_records'] = sum(map(len, people.values()))
    counts['targets'] = len(rows)
    return rows, dict(counts, by_section=sections)


def combine_editions(current, recent, historical, past, day):
    """Preserve the latest corporate fields and each distinct historical certificate."""
    rows = {r['enterprise_id']:r for r in current}
    overlap = 0
    for candidate in historical:
        previous = rows.get(candidate['enterprise_id'])
        if not previous:
            rows[candidate['enterprise_id']] = candidate
            continue
        overlap += 1
        for field in ('phone','email'):
            if not previous[field] and candidate[field]:
                previous[field] = candidate[field]
                previous.setdefault('field_sources',{})[field] = candidate['source']
        previous['segments'] = sorted(set(previous['segments'] + candidate['segments']))
        detail = previous['cidb']
        detail['evidence'].extend(candidate['cidb']['evidence'])
        detail['count'] = len({v['pps'] for v in detail['evidence']})
        detail['active'] = len({v['pps'] for v in detail['evidence'] if certificate_status(v['expiry'],day)=='in_date'})
    stats = {key:recent.get(key,0)+past.get(key,0) for key in set(recent)|set(past) if key!='by_section'}
    return list(rows.values()), dict(stats, targets=len(rows), overlap=overlap, editions={'2025':recent,'2024':past})


def combine(previous, incoming):
    """Keep each source independent. Project a single enterprise and only fill absent fields."""
    rows = {r['enterprise_id']: r for r in previous}
    added = enriched = existing = 0
    for row in incoming:
        key = row['enterprise_id']
        prior = rows.get(key)
        if prior is None:
            added += 1
            rows[key] = row
        else:
            merged = dict(prior, cidb=row['cidb'], segments=sorted(set(prior.get('segments',[])+row.get('segments',[]))))
            for field in ('phone','email'):
                if not merged[field]:
                    merged[field] = row[field]
                    if row[field]:
                        merged['field_sources'] = dict(merged.get('field_sources',{}), **{field:row['source']})
            if any(merged[k] != prior[k] for k in ('phone','email')):
                enriched += 1
            else:
                existing += 1
            rows[key] = merged
    return list(rows.values()), dict(added=added, enriched=enriched, existing=existing)
