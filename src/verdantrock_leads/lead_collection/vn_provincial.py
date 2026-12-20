"""Vietnam provincial evidence and verified, local-only cross-source supplementation."""
import re
from urllib.parse import urlsplit
from .vietnam import classify,fold,make_row,telephone,mailbox
from .vn_yellow import tax_number
from .vn_provincial_match import legal_name

CREDIT='越南山罗省政府 · data.sonla.gov.vn'


def reviewed(record):
    """Parse only business evidence from the separately approved local sample projection."""
    if record.get('group')!='SL' or record.get('screen')!='candidate':
        return None
    sectors={'商品混凝土':['mix'],'预制混凝土路缘石及联锁制品':['precast']}
    source=record['source_url']
    phone_url=record['phone_url']
    if (urlsplit(source).netloc!='data.sonla.gov.vn' or not source.startswith('https://')
            or not phone_url.startswith('https://') or urlsplit(phone_url).netloc not in
            ('data.sonla.gov.vn','betongsonla.com','masothue.com')
            or (urlsplit(phone_url).netloc=='masothue.com' and record['id']!='S40')):
        raise ValueError('unexpected evidence')
    row=make_row(record['name'],record['address'],telephone(record.get('phone_vn') or ''),'',
                 sectors.get(record['business']),record['business'],source,CREDIT+'（本地样本）')
    if not row:
        return None
    row.update(address_type='生产地址',tax_id=tax_number(record.get('tax_id') or ''),
               aliases=[record['alias']] if record.get('alias') else [],field_sources={'phone':phone_url},
               business_evidence=record['note'][:350])
    for url in [record.get('identity_url'),record.get('support_url'),phone_url]:
        if url and url not in row['sources']:
            if url!=phone_url and not url.startswith('https://data.sonla.gov.vn/'):
                raise ValueError('unexpected corroboration')
            row['sources'].append(url)
    return row


def parse_table(raw,group,page):
    """Validate page advancement independently from duplicate notices or changing row numbers."""
    from html import unescape
    text=raw.decode('utf-8-sig')
    def clean(cell):
        return ' '.join(unescape(re.sub('<[^>]*>',' ',cell)).split())
    rows=[[clean(cell) for cell in re.findall(r'<t[dh]\b[^>]*>(.*?)</t[dh]>',tr,re.I|re.S)]
          for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>',text,re.I|re.S)]
    if len(rows)<2 or not rows[0] or fold(rows[0][0])!='stt':
        raise ValueError('missing government table')
    header=rows.pop(0)
    expected={'conformity':{4:'ten to chuc',5:'dia chi',7:'thong tin lien he',8:'ten san pham'},
              'registration':{2:'ma so doanh nghiep',3:'ten doanh nghiep',4:'dia chi',6:'email',9:'nganh nghe'},
              'enterprises':{5:'dia chi',6:'dien thoai'}}
    if group not in expected or any(i>=len(header) or not fold(header[i]).startswith(label)
                                    for i,label in expected[group].items()):
        raise ValueError('column drift')
    if len(rows)>10 or any(len(x)!=len(header) or x[0]!=str(10*(page-1)+i) for i,x in enumerate(rows,1)):
        raise ValueError('page drift')
    return rows


def disclosures(entries):
    """Use the declared product only. A standard cited on a plastic pipe is not concrete evidence."""
    candidates=[]
    excluded=duplicate=review=0
    seen=set()
    for cells,url in entries:
        number,date,name,address,contact,product=(cells[i] for i in (1,2,4,5,7,8))
        key=(fold(number),tuple(int(n) for n in re.findall(r'[0-9]+',date)),legal_name(name),fold(product))
        if key in seen:
            duplicate+=1
            continue
        seen.add(key)
        keys,_=classify(product,producer=True)
        subject=fold(product)
        if (re.search(r'\bgach terr?azz?o\b',subject) and '7744' in cells[9]):
            keys=['precast']
        if (not keys or re.search(r'\b(phan phoi|dai ly|thi cong|kinh doanh|nhap khau|thiet bi)\b',subject)
                or not re.search(r'\b(cong ty|cty|ctcp|doanh nghiep|hop tac xa)\b',fold(name))):
            excluded+=1
            continue
        row=make_row(name,address,telephone(contact),mailbox(contact),keys,product,url,CREDIT+' · 产品符合标准公示')
        if not row or not number:
            review+=1
            continue
        row.update(tax_id='',notices=[number],address_type='企业联系地址')
        candidates.append(row)
    return candidates,excluded,duplicate,review


def registration(cells,url,*,contact=False):
    # Some exports transpose business ID and legal name, while headings stay unchanged.
    tax=tax_number(cells[2] if not contact else cells[4])
    name=cells[3]
    if contact and not tax and tax_number(name):
        tax,name=tax_number(name),cells[4]
    address=cells[5] if contact else cells[4]
    if not tax or not name or not address:
        return None
    return dict(tax_id=tax,name=name,address=address,source=url,phone=telephone(cells[6]) if contact else '',
                email='' if contact else mailbox(cells[6]),business='' if contact else cells[9])


def join_register(row,register):
    """Same legal name plus tax number, phone, or corroborating street and locality evidence."""
    names={legal_name(v) for v in [row['name'],*row.get('aliases',[])]}
    hits=[]
    for record in register:
        if legal_name(record['name']) not in names:
            continue
        if row.get('tax_id'):
            if record['tax_id']!=row['tax_id']:
                continue
        elif not (row.get('phone') and row['phone']==record['phone']):
            def parts(value):
                return re.sub(r'^(so (nha )?)?0*','',fold(value)).split()
            a,b=parts(row['address']),parts(record['address'])
            full_address=(len(a)>=9 and 'huyen' in a and 'xa' in a and a==b[:len(a)])
            def district(words):
                text=' '.join(words)
                return re.sub(r' (?:tinh )?son la(?: viet nam)?$','',text).split()[-2:]
            numbered=(len(a)>=6 and a[0].isdigit() and a[:4]==b[:4]
                      and ' '.join(district(a)) in ' '.join(b))
            if not (full_address or numbered):
                continue
        hits.append(record)
    if len({v['tax_id'] for v in hits})!=1:
        return row
    result=dict(row,tax_id=hits[0]['tax_id'],field_sources=dict(row.get('field_sources',{})),sources=list(row['sources']))
    for record in hits:
        if record['source'] not in result['sources']:
            result['sources'].append(record['source'])
        for key in ('phone','email'):
            if not result.get(key) and record.get(key):
                result[key]=record[key]
                result['field_sources'][key]=record['source']
    return result


def registered_producers(register, *, missing=None):
    """Require actual production evidence; a trade description or code on its own is insufficient."""
    candidates=[]
    for record in register:
        line=fold(record['business'])
        if not re.search(r'\b(san xuat|che tao)\b',line):
            continue
        if re.search(r'\b(thuong mai|dai ly|ban buon|thiet bi|may moc|dich vu)\b',line):
            continue
        if line.startswith('2395 '):
            # Require the registered activity, not a bare code, and do not infer ready-mix.
            if 'san xuat be tong' not in line:
                continue
            keys=['precast']
        else:
            keys,_=classify(record['business'])
        if not keys:
            continue
        entry=join_register(dict(record,sources=[record['source']]),register)
        row=make_row(entry['name'],entry['address'],entry['phone'],entry['email'],keys,entry['business'],
                     entry['source'],CREDIT+' · 企业登记')
        if not row and missing is not None:
            missing.add(entry['tax_id'])
        if row:
            if line.startswith('2395 '):
                row['company_type']='混凝土及水泥制品生产'
            row.update(address_type='注册地址',tax_id=entry['tax_id'],field_sources=entry.get('field_sources',{}),
                       sources=entry.get('sources',[entry['source']]))
            candidates.append(row)
    return candidates
