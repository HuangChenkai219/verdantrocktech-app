"""Vietnam company cards and provincial price notices. Never join by a shared phone."""
from collections import Counter
from datetime import datetime
from html import unescape
import re
import unicodedata

from ..enrichment.contacts import parse_phone, parse_email
from .contracts import stable_id
from .target_markets import LABELS

TERMS={
 'spun':('cọc bê tông ly tâm','cọc PHC','cọc PC','cọc ống ly tâm','bê tông ly tâm','cột điện ly tâm','cọc dự ứng lực PHC'),
 'precast':('cấu kiện bê tông','cấu kiện đúc sẵn','bê tông đúc sẵn','cống bê tông','ống cống bê tông','gạch bê tông','cọc bê tông cốt thép','cọc vuông','bó vỉa bê tông','cột điện bê tông','phụ kiện bê tông','con kê bê tông','tấm tường bê tông','hố ga bê tông','bê tông dự ứng lực'),
 'mortar':('vữa khô','vữa trộn sẵn','vữa xây','vữa tô','vữa không co ngót','vữa sửa chữa','keo dán gạch','tấm xi măng','bê tông khí chưng áp','gạch xi măng','gạch không nung','vữa xi măng'),
 'project':('khoan phụt vữa','phun vữa áp lực','gia cố nền đất bằng xi măng','cọc xi măng đất','jet grouting','trộn sâu','bơm vữa gia cố','phun vữa xi măng'),
 'mix':('bê tông tươi','bê tông thương phẩm','bê tông trộn sẵn','trạm trộn bê tông','bê tông cường độ cao','bê tông tự lèn','bê tông lạnh','bê tông nhẹ','bê tông siêu tính năng'),
 'cement':('xi măng','trạm nghiền xi măng','nhà máy xi măng','xi măng poóc lăng','chất kết dính','nghiền clinker'),
}
LABEL={'spun':'管桩与离心制品','mix':'商品混凝土','precast':'预制混凝土','project':'专项工程应用','cement':'水泥','mortar':'砂浆与水泥基建材'}


def fold(value):
    s=unicodedata.normalize('NFD',value.casefold().replace('đ','d'))
    return ' '.join(re.findall(r'[a-z0-9]+',''.join(c for c in s if not unicodedata.combining(c))))


def identity(name):
    key=fold(name)
    for a,b in (('cong ty co phan','ctcp'),('cong ty cp','ctcp'),('cty cp','ctcp'),
                ('cong ty trach nhiem huu han','cttnhh'),('cong ty tnhh','cttnhh'),('cty tnhh','cttnhh'),
                ('mot thanh vien','mtv')):
        key=re.sub(r'\b'+a+r'\b',b,key)
    return stable_id('VN','company',key)


def telephone(text):
    if re.search(r'cá nhân|private|personal|riêng tư|^\s*fax\b',text,re.I):
        return ''
    text=re.split(r'\bfax\b|(?:máy lẻ|ext)\s*[:.]?',text,maxsplit=1,flags=re.I)[0]
    # ASEM lists several local subscribers under one country/area prefix.
    shared=re.match(r'^\s*\(\+?84[\s-]+(2\d{1,2})\)\s*(.*)$',text)
    if shared:
        prefix,rest=shared.groups()
        for subscriber in re.split(r'[-–/,;|]',rest):
            digits=re.sub(r'[\s.]','',subscriber)
            if len(prefix+digits)==10 and digits.isdigit():
                parsed=parse_phone('+84'+prefix+digits,'VN')
                if parsed.normalized and parsed.plan_valid:
                    return parsed.normalized
            if re.fullmatch('0[35789][0-9]{8}',digits):
                parsed=parse_phone('+84'+digits[1:],'VN')
                if parsed.normalized and parsed.plan_valid:
                    return parsed.normalized
    for part in re.split(r'[,;/|]|(?:\s+[-–]\s+)|\s+(?=0[35789]\d{7,})',text):
        digits=re.sub(r'[\s().+–-]','',part)
        if digits.startswith('0'):
            digits='84'+digits[1:]
        if re.fullmatch(r'84[235789]\d{8,9}',digits):
            value=parse_phone('+'+digits,'VN')
            if value.normalized and value.plan_valid:
                return value.normalized
    return ''


def mailbox(text):
    if re.search('cá nhân|private|personal',text,re.I):
        return ''
    for value in re.findall(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}",text):
        if not value.lower().endswith('.gov.vn'):
            mail=parse_email(value).normalized
            if mail:
                return mail
    return ''


WORDS={k:tuple(' '+fold(w)+' ' for w in terms) for k,terms in TERMS.items()}
ANCILLARY=re.compile(r'\b(?:vo bao xi mang|bao bi xi mang|may tao bot|may san xuat|phu tung thay the|bao tri|bao duong|thiet bi cho nha may|xay dung nha may|lap dat nha may|cho cac nha may)\b')


def ancillary_only(text):
    """A factory customer or a machine's output is not the registrant's product."""
    return bool(ANCILLARY.search(fold(text)))


def classify(text, *, producer=False):
    found=set()
    claims=[]
    # Lists of outputs may span punctuation. Carry the verb only into an
    # explicitly named product, never into another activity or another card.
    text=re.sub(r';\s*(?=cấu kiện bê tông\b)',', ',text,flags=re.I)
    named_list=False
    producing=False
    for item in re.split(r'[\n;•]+|\.\s+|\s[-+]\s',text):
        line=' '+fold(item)+' '
        if not line.strip():
            continue
        if re.search(r'\b(san xuat|che tao|gia cong)\b',line) and not ancillary_only(line):
            producing=True
        if ' san pham chinh ' in line:
            named_list=producing
        if ancillary_only(line):
            continue
        if re.search(r'\b(?:chuyen giao cong nghe|son chong tham|son pha xi mang|may moc|san xuat thiet bi)\b',line):
            continue
        if re.search(r'\bsan xuat\b',line):
            line=re.sub(r'\b(?:be tong nhua(?: nong)?|phu gia (?:be tong|xi mang))\b',' ',line)
        if re.search(r'\b(?:be tong nhua|khuon|thiet bi|may tron|phu gia|may bom|van chuyen|khong san xuat)\b',line):
            continue
        keys={k for k,terms in WORDS.items() if any(w in line for w in terms)}
        if re.search(r'\b(?:san pham be tong|gach tu chen|gach bloc|gach block|san pham tu xi mang)\b',line):
            keys.add('precast')
            if 'san pham tu xi mang' in line and line.count('xi mang')==1:
                keys.discard('cement')
        if 'project' in keys:
            keys-={'mortar','cement'}
        elif 'mortar' in keys:
            keys.discard('cement')
            if 'be tong khi chung ap' in line:
                keys.discard('precast')
        if 'spun' in keys:
            keys.discard('precast')
        if not keys and re.search(r'\bsan xuat (?:cac loai )?be tong\b',line):
            keys.add('precast' if ' duc san ' in line else 'mix')
        if not keys:
            continue
        if not producer and not named_list and 'project' not in keys and not re.search(r'\b(san xuat|che tao|gia cong|nha may|tram tron|tram nghien)\b',line):
            continue
        if producer and re.search(r'\b(phan phoi|dai ly|cua hang|kinh doanh|thuong mai)\b',line) and 'san xuat' not in line:
            continue
        found.update(keys)
        claims.append(item.strip(' -+•')[:190])
    return [k for k in TERMS if k in found],claims


def make_row(name,address,phone,email,keys,claim,source,credit):
    if not keys or not name.strip() or not address.strip(' -:.,') or not (phone or email):
        return None
    return dict(enterprise_id=identity(name),country_code='VN',name=name.strip(),address=address.strip(),
                address_type='企业联系地址',company_type=LABEL[keys[0]],segments=keys,phone=phone,email=email,
                product=claim[:210],source=source,sources=[source],expiry='',attribution=credit)


def parse_asem(body,source):
    cards=re.split(r'<a\b[^>]*[?&]Biz_id=(\d+)[^>]*>',body.decode('utf-8-sig'),flags=re.I)
    if len(cards)<3:
        raise ValueError('missing_company_cards')
    rows=[]
    counts=Counter(records=0)
    for key,part in zip(cards[1::2],cards[2::2]):
        counts['records']+=1
        title,_,data=part.partition('</a>')
        name=' '.join(unescape(re.sub('<[^>]*>',' ',title)).split())
        data=re.split('Cập nhật:|©|<footer',data,maxsplit=1,flags=re.I)[0]
        lines=unescape(re.sub('<[^>]+>',' ',re.sub(r'<br\s*/?>','\n',data,flags=re.I))).replace('\xa0',' ')
        def field(label):
            match=re.search(r'(?:^|\n)[^\S\n]*(?:'+label+r')[^\S\n]*:[^\S\n]*([^\n]*)',lines,re.I)
            return ' '.join(match[1].split()) if match else ''
        address=field('Địa chỉ')
        phone=telephone(field('Tel|Điện thoại|ĐT'))
        email=mailbox(field('Email|E-mail'))
        business=re.split('Lĩnh vực hoạt động\\s*:',lines,flags=re.I)
        keys,claims=classify(business[-1] if len(business)>1 else '')
        row=make_row(name,address,phone,email,keys,' · '.join(claims),source+'#Biz_id='+key,'Asemconnectvietnam.gov.vn · Bộ Công Thương')
        if row:
            rows.append(row)
        else:
            counts['unrelated_or_trade' if not keys else 'incomplete']+=1
    return rows,dict(counts)


def merge(rows):
    index={}
    for item in rows:
        key=item['enterprise_id']
        if key not in index:
            index[key]={**item,'sources':list(item['sources']),'segments':list(item['segments'])}
            continue
        old=index[key]
        old['sources']=list(dict.fromkeys(old['sources']+item['sources']))
        old['segments']=list(dict.fromkeys(old['segments']+item['segments']))
        for field in ('phone','email'):
            if not old[field] and item[field]:
                old[field]=item[field]
                old.setdefault('field_sources',{})[field]=item['source']
    return list(index.values())


def parse_notice(raw,source):
    """Use an explicit contact heading and its own manufacturer column on the same page."""
    import pypdfium2 as pdf
    from .cidb import PDF_LOCK
    from .vn_notices import spatial_rows
    rows=[]
    counts=Counter(records=0)
    with PDF_LOCK:
        doc=pdf.PdfDocument(raw)
        try:
            counts['pages']=len(doc)
            for i in range(len(doc)):
                pg=doc[i]
                text=pg.get_textpage()
                try:
                    data=text.get_text_bounded().replace('\r','')
                    spatial=spatial_rows(text,data,source+'#page='+str(i+1))
                    rows.extend(spatial)
                    counts['records']+=len(spatial)
                finally:
                    text.close()
                    pg.close()
                if not data.strip():
                    counts['image_pages']+=1
                    continue
                headings=list(re.finditer(r'(?im)^[ \t]*((?:công ty|cty|doanh nghiệp|nhà máy)[^\n(]{3,142})\(\s*địa chỉ\s*:\s*([^;()]{8,232});\s*(?:số\s*)?(?:điện thoại|đt|sđt)\s*:\s*([+\d. \t/-]{8,46})',data))
                for j,match in enumerate(headings):
                    name,addr,tel=match.groups()
                    block=data[match.end():headings[j+1].start() if j+1<len(headings) else len(data)]
                    block=re.split(r'\n\s*[IVX]+\.\s+',block,maxsplit=1)[0][:1100]
                    words=fold(block)
                    # A dealer mentioning someone else's goods does not establish manufacture.
                    anchor=re.sub(r'^(cong ty|cty) (tnhh|co phan|cp) ','',fold(name))
                    if len(anchor)<5 or anchor not in words:
                        continue
                    keys,_=classify(' '.join(block.split()),producer=True)
                    if not keys:
                        continue
                    counts['records']+=1
                    row=make_row(' '.join(name.split()),' '.join(addr.split()),telephone(tel),'',keys,
                                 next((w for w in TERMS[keys[0]] if fold(w) in words),LABEL[keys[0]]),
                                 source+'#page='+str(i+1),'越南省级建设主管部门 · 建材价格公告')
                    if row:
                        rows.append(row)
        finally:
            doc.close()
    return rows,dict(counts)
