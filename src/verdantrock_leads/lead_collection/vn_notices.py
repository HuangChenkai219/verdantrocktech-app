"""Spatial extraction of provincial producer rows. PDF coordinates are bottom-up."""
import re
from .vietnam import fold, telephone, make_row, identity
from .target_markets import LABELS

PHONE = re.compile(r'\b(?:số\s*)?(?:điện thoại|đt|sđt|tel|hotline)(?:\s+liên\s+(?:lạc|hệ))?\s*[:.]?\s*',re.I)
ADDRESS = re.compile(r'\b(?:địa chỉ|đ/c|đc|d/c|đ\.c|giá tại nơi bán)(?:\s*[:.]\s*|\s+)',re.I)
COMPANY = re.compile(r'^(?:chi nhánh\s*[-–]?\s*)?(?:công ty|cty|công ti|doanh nghiệp|dntn|ctcp|nhà máy|xí nghiệp)\b',re.I)
CREDIT = '越南建设经济研究院 · 省级建设主管部门建材公告'
PATTERNS = [
    ('spun',r'\b(?:phc|coc (?:be tong )?(?:ly tam|du ung luc ly tam)|(?:cot|tru) dien (?:be tong )?ly tam)\b'),
    ('mix',r'\b(?:be tong (?:thuong pham|tuoi|tron san|b\d+|mac \d+|m ?\d{2,3}|da 1x2 m\d+)|btxm cac loai|tram tron be tong)\b'),
    ('precast',r'\b(?:be tong (?:duc san|du ung luc|cot soi)|coc be tong|cong (?:tron |hop )?(?:be tong|btct)|ong cong|gach (?:be tong|khong nung|xi mang)|cau kien (?:lap ghep|be tong)|tam be tong)\b'),
    ('mortar',r'\b(?:vua (?:kho|xay|rot|tron san|khong co ngot|sua chua)|tam xi mang|keo dan gach|be tong khi chung ap)\b'),
    ('cement',r'\b(?:xi mang (?:[a-z ]{0,20})?(?:pcb|pc|pooc lang|bao|xa|vicem)|clinker)\b'),
]


def product_keys(lines):
    text=fold(' '.join(lines))
    found=[k for k,expr in PATTERNS if re.search(expr,text)]
    if 'spun' in found:
        found=[k for k in found if k!='precast']
    if 'cement' in found and (len(found)>1 or 'son ' in text or 'chong tham' in text):
        found.remove('cement')
    return found


def contact(raw, allow_unlabelled=False):
    text=' '.join(raw.replace('\x02',' ').split())
    if not COMPANY.match(text) or re.search(r'\b(?:đại lý|nhà phân phối|cửa hàng)\b',text,re.I):
        return
    # ĐT 943 can be a provincial road. Accept only a labelled number with
    # a domestic or international prefix, never the road as the phone.
    tag=next((m for m in PHONE.finditer(text) if re.match(r'(?:0|\+?84)\d',text[m.end():].lstrip())),None)
    if not tag and allow_unlabelled:
        tag=re.search(r'\s+[-–:]\s*(?=0\d[\d. -]{7,})',text)
    if not tag:
        return
    before=text[:tag.start()].strip(' .-:;,(')
    after=text[tag.end():].strip()
    match=re.match(r'(?:\+?84|0)[\d.() /,–-]{7,55}',after)
    if not match:
        return
    tel=telephone(match[0].strip(' .-;,/()'))
    if not tel:
        return
    a=ADDRESS.search(before)
    if a:
        name,address=before[:a.start()],before[a.end():]
    elif ADDRESS.search(after):
        name,address=before,ADDRESS.split(after,maxsplit=1)[1]
    else:
        parts=re.split(r'\.\s*\(|[;:]|,\s*(?=(?:số |ấp |phường |xã |lô |khu |\d|đường |tổ ))|\.\s+(?=Số )',before,maxsplit=1,flags=re.I)
        if len(parts)!=2:
            return
        name,address=parts
    address=re.split(r'cập nhật|giá (?:tại|bán)|công văn|đến khi',address,flags=re.I)[0].strip(' ()-.,;:')
    name=re.sub(r'^chi nhánh\s*[-–]?\s*(?=công ty|cty)','',name,flags=re.I).strip(' .,-;:(')
    name=re.sub(r'(?i)^(?:chi nhánh\s+)|(?:[. ]+đc)$|\s*-\s*chi nhánh tỉnh.*$', '',name).strip(' .')
    if 'kinh doanh tiep thi' in fold(name) or not 7<=len(name)<=135 or not 8<=len(address)<=230 or re.search(r'\d{6}|địa chỉ|báo giá|giá tại|liên hệ',name,re.I):
        return
    return name,address,tel


def positions(tp):
    offset=0
    points=[]
    for line in tp.get_text_range().splitlines(keepends=True):
        if line.strip():
            x,y,_,_=tp.get_charbox(offset)
            points.append((round(x),round(y),line.strip()))
        offset+=len(line)+sum(ord(c)>65535 for c in line)
    return sorted(points,key=lambda p:(-p[1],p[0]))


def row_for(info,keys,source):
    return make_row(*info,'',keys,' · '.join(LABELS[k] for k in keys),source,CREDIT)


def heading_rows(lines,source):
    headers=[(y,v) for x,y,v in lines if x<=42 and (COMPANY.match(v) or PHONE.search(v) or re.match('hộ kinh doanh|cửa hàng',v,re.I))]
    rows=[]
    for i,(top,heading) in enumerate(headers):
        info=contact(heading)
        if not info:
            continue
        end=headers[i+1][0] if i+1<len(headers) else 18
        block=[(x,v) for x,y,v in lines if end<y<top]
        keys=product_keys([v for x,v in block if 30<=x<203])
        if not keys and any(30<=x<=90 and 'be tong thuong' in fold(v) for x,v in block):
            if any('pham' in fold(v) for x,v in block if 30<=x<95):
                keys=['mix']
        if not keys:
            continue
        producer=fold(' '.join(v for x,v in block if 388<=x<=466))
        distinctive=re.sub(r'^(?:cong ty|cty|nha may|doanh nghiep) (?:(?:tnhh|cp|co phan|mtv|mot thanh vien) )*','',fold(info[0]))
        # A priced supplier and the printed manufacturer must be the same entity.
        if not distinctive or not (distinctive in producer or
                len(distinctive.split())>=3 and ' '.join(distinctive.split()[-3:]) in producer):
            continue
        rows.append(row_for(info,keys,source))
    return rows


def table_rows(lines,source):
    """Use one company/contact column and the product band at the same vertical position."""
    rows=[]
    seen=set()
    cells=[(x,y,s) for x,y,s in lines if 190<=x<=310 and COMPANY.match(s)]
    for i,(x,y,s) in enumerate(cells):
        bottom=max(y-62,cells[i+1][1] if i+1<len(cells) else 0)
        details=' '.join(v for a,b,v in lines if bottom<b<=y and x-6<=a<=x+30)
        info=contact(details,True)
        if not info:
            continue
        desc=[v for a,b,v in lines if bottom<b<=y+3 and a<x-12 and a<173]
        keys=product_keys(desc)
        if not keys or 'be tong nhua' in fold(' '.join(desc)):
            continue
        marker=identity(info[0]),tuple(keys)
        if marker not in seen:
            seen.add(marker)
            rows.append(row_for(info,keys,source))
    return rows


def spatial_rows(tp,data,source):
    if not re.search(r'(?i)bê\s*tông|gạch|xi\s*măng|vữa|phc|btct',data):
        return []
    if not PHONE.search(data) and not re.search(r'0\d{8,}',data):
        return []
    lines=positions(tp)
    if 'An-Giang' in source:
        return heading_rows(lines,source)
    return table_rows(lines,source)
