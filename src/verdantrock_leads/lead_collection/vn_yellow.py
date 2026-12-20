"""Company-owned fields only. Category and shared contacts are not identity evidence alone."""
from html import unescape
import re
from urllib.parse import urljoin, urlsplit

from .vietnam import fold, identity, make_row, classify, telephone, mailbox, merge


def legal_name(value):
    name=fold(value)
    for term,abbr in (('cong ty','cty'), ('trach nhiem huu han','tnhh'), ('co phan','cp'),
                      ('mot thanh vien','mtv'), ('san xuat','sx'), ('thuong mai','tm'),
                      ('dich vu','dv'), ('xay dung','xd'), ('dau tu','dt'), ('va',''),
                      ('ctcp','cty cp'), ('cttnhh','cty tnhh')):
        name=re.sub(r'\b'+term+r'\b',abbr,name)
    return ''.join(name.split())


def tax_number(value):
    value=re.sub(r'[\s.-]', '', value)
    return value if re.fullmatch(r'[0-9]{10}(?:[0-9]{3})?',value) and len(set(value))>1 else ''


def match(row, previous):
    """Return a unique existing key, review for ambiguity or None for a distinct company."""
    tax=row.get('tax_id','')
    hits=set()
    same=set()
    corroborated=set()
    name=legal_name(row['name'])
    for old in previous:
        eid=old['enterprise_id']
        if tax and old.get('tax_id'):
            if tax==old['tax_id']:
                hits.add(eid)
            continue
        if name!=legal_name(old['name']):
            continue
        same.add(eid)
        if (any(row.get(k) and row[k]==old.get(k) for k in ('phone','email'))
                or (row.get('address') and fold(row['address'])==fold(old['address']))
                or set(row.get('profiles',[])).intersection(old.get('profiles',[]))):
            corroborated.add(eid)
    if hits:
        return next(iter(hits)) if len(hits)==1 else 'review'
    if same:
        return next(iter(corroborated)) if len(corroborated)==1 else 'review'
    return None


def overlay(before, new):
    """Combine only currently usable observations. Never copy one source into another's blob."""
    if not before:
        return new
    row=merge([dict(before,field_sources=dict(before.get('field_sources',{}))),new])[0]
    for key in ('tax_id','website'):
        if not row.get(key) and new.get(key):
            row[key]=new[key]
    row['profiles']=list(dict.fromkeys(before.get('profiles',[])+new.get('profiles',[])))
    row['attribution']=' · '.join(dict.fromkeys([before['attribution'],new['attribution']]))
    return row


CODES={'P':'491959','M':'3092245','C':'67210'}
SECTORS={'离心管桩':'spun','干混砂浆':'mortar','商品混凝土':'mix','预制混凝土':'precast',
         '水泥与胶凝材料':'cement','专项工程应用':'project'}
CREDIT='越南黄页 · Trang Vàng Việt Nam'


def trusted(url):
    parts=urlsplit(url)
    return (parts.scheme=='https' and parts.netloc in ('trangvangvietnam.com','www.trangvangvietnam.com')
            and not re.search(r'[\\\x00-\x20]|%2e|%2f|%5c|\.\.',url,re.I))


def listing(url):
    if trusted(url) and not urlsplit(url).query and not urlsplit(url).fragment:
        found=re.fullmatch(r'/listings/([1-9][0-9]{0,12})/[a-zA-Z0-9._%-]+',urlsplit(url).path)
        if found:
            return found[1]


def reviewed(records):
    """Only the reviewed, company-linked subset. Positions are provenance, never business proof."""
    result=[]
    for record in records:
        if record.get('group')!='YP':
            continue
        link=record['source_url']
        number=listing(link)
        if not number or number!=record['listing_id']:
            raise ValueError('invalid listing')
        positions=record['positions']
        if not positions or not all(re.fullmatch('[PMC][1-9][0-9]*',p) for p in positions):
            raise ValueError('category')
        categories=[v for k,v in CODES.items() if any(p.startswith(k) for p in positions)]
        segments=[v for k,v in SECTORS.items() if k in record['business'].split('、')]
        row=None
        if record['screen']=='candidate' and record['note'].strip():
            row=make_row(record['name'],record['address'],telephone(record.get('phone_vn','')),
                         mailbox(record.get('email','')),segments,record['business'],link,CREDIT+'（本地核实资料）')
            if row:
                row.update(tax_id=tax_number(record.get('tax_id','')),profiles=[number],
                           website=record.get('domain',''),business_evidence=record['note'][:400])
                if record.get('support_url'):
                    support=urlsplit(record['support_url'])
                    if support.scheme!='https' or support.hostname.removeprefix('www.')!=row['website'].removeprefix('www.'):
                        raise ValueError('invalid business corroboration')
                    row['sources'].append(record['support_url'])
        result.append(dict(categories=categories,profile=number,row=row,sponsored=record.get('sponsored'),
                           decision='excluded' if record['screen']=='exclude' else 'review'))
    return result


def directory(html,origin):
    """Only links in the same category; one fetch per archive ID across rankings and host aliases."""
    pages={}
    details={}
    for href in re.findall(r'<a\b[^>]*?\bhref\s*=\s*["\x27]([^"\x27]+)',html,re.I):
        url=urljoin(origin,unescape(href).strip()).split('#')[0]
        if not trusted(url):
            continue
        parts=urlsplit(url)
        page=re.fullmatch(r'(?:page|p|trang)=([1-9][0-9]{0,3})',parts.query,re.I)
        if page and parts.path==urlsplit(origin).path:
            pages[int(page[1])]=url
        elif num:=listing(url):
            details.setdefault(num,url)
    if not details:
        raise ValueError('empty listing page')
    return pages,details


def profile(html,url):
    """A profile needs its own production/application claim. Never assign footer contacts."""
    number=listing(url)
    if not number:
        raise ValueError('untrusted listing')
    html=re.split(r'<footer\b|<(?:div|section)[^>]*(?:id|class)=["\x27](?:footer|related|similar)',html,flags=re.I)[0]
    html=re.sub(r'<(script|style|nav|header)\b.*?</\1>',' ',html,flags=re.I|re.S)
    def clean(s):
        return ' '.join(unescape(re.sub('<[^>]*>',' ',s)).split())
    heading=re.search(r'<h1\b[^>]*>(.*?)</h1>',html,re.I|re.S)
    if not heading:
        raise ValueError('company heading missing')
    lines=[clean(v) for v in re.split(r'<(?:br\b[^>]*|/(?:p|li|div|tr|h[1-6]))>',html,flags=re.I) if clean(v)]
    def field(pattern):
        for i,line in enumerate(lines):
            found=re.match(r'^(?:'+pattern+r')\s*:?\s*(.*)',line,re.I)
            if found:
                return found[1] or (lines[i+1] if i+1<len(lines) else '')
        return ''
    name=field('Tên công ty|Tên doanh nghiệp') or clean(heading[1])
    name=re.split(r'\s+[-–]\s+(?=(?:Công Ty|CTY|Doanh Nghiệp)\b)',name,flags=re.I)[-1]
    addr=field('Địa chỉ(?: trụ sở)?|Trụ sở chính|Văn phòng')
    phone=telephone(field('Điện thoại|Tel|Hotline|ĐT'))
    email=mailbox(field('Email|E-mail'))
    for kind,value in re.findall(r'href=["\x27](tel|mailto):([^"\x27?]*)',html,re.I):
        if kind.lower()=='tel' and not phone:
            phone=telephone(value)
        elif kind.lower()=='mailto' and not email:
            email=mailbox(value)
    desc='\n'.join(lines)
    producer='san xuat' in fold(field('Loại hình(?: kinh doanh)?'))
    keys,claims=classify(desc,producer=producer)
    if not keys:
        return None
    row=make_row(name,addr,phone,email,keys,claims[0],url,CREDIT)
    if not row:
        raise ValueError('incomplete')
    row.update(tax_id=tax_number(field('Mã số thuế|MST')),profiles=[number])
    return row
