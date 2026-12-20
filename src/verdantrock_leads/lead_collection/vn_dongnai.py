"""Đồng Nai construction price table. Read the manufacturer's own grout line only."""
import re

from .cidb import PDF_LOCK
from .vietnam import make_row, merge, telephone

# The PDF labels cement grout under Sơn (paint). The specific product is
# decisive. Anchor through packaging, manufacturer and origin, stopping at
# the first price. No neighboring row, delivery point or sales agent may fill
# missing fields. Secondary numbers vary across price lines and are not used.
_GROUT = re.compile(
    r'\b(?P<product>(?:Grout\s*[-–]\s*)?Vữa (?:tự chảy )?không co ngót) '
    r'ba\s*o \d+(?:[.,]\d+)?\s*kg '
    r'(?P<name>(?:công ty|cty) [\w .&-]{3,105}?) Việt Nam Tại Kho bên bán '
    r'(?P<tel>0[235789]\d{8,9})(?: [-–] 0\d{9,10})? '
    r'(?P<address>(?:Số )?\d{1,5}[\w/-]*, [\w\s.,/-]{8,142}?) '
    r'(?=\d{1,3}(?:\.\d{3})+(?:\s|$))', re.I)
_CREDIT = '越南建设经济研究院 · 同奈省建设主管部门建材价格公告 · 电话取自运输栏'


def project(pages, url):
    rows = []
    count = 0
    for index, text in pages:
        count += 1
        text = ' '.join(text.split())
        header = text.casefold()
        if ('nhà sản xuất xuất xứ' not in header or 'vận chuyển ghi chú' not in header
                or re.search(r'nhà phân phối|đơn vị báo giá|đơn vị cung (?:cấp|ứng)', header.split('khu vực', 1)[0])):
            continue
        for found in _GROUT.finditer(text):
            name = found['name']
            if re.search(r'\b(?:đại lý|phân phối|cửa hàng|bán lẻ|công ty .*công ty)\b|\d{7}',name,re.I):
                continue
            row = make_row(name, found['address'], telephone(found['tel']), '', ['mortar'],
                           found['product'], f'{url}#page={index}', _CREDIT)
            if row:
                row.update(address_type='公告备注地址',
                           field_sources={'phone': row['source']},
                           business_evidence='同一产品行列明生产商。电话与卖方仓库交货条件同列，地址列于备注，未标明为工厂或注册地址。')
                rows.append(row)
    unique = merge(rows)
    return unique, dict(pages=count,records=len(rows),unique=len(unique),duplicates=len(rows)-len(unique))


def parse(raw, url):
    import pypdfium2 as pdf

    def pages(doc):
        for index in range(len(doc)):
            page = doc[index]
            try:
                text = page.get_textpage()
                try:
                    yield index+1, text.get_text_bounded()
                finally:
                    text.close()
            finally:
                page.close()

    with PDF_LOCK:
        doc = pdf.PdfDocument(raw)
        try:
            return project(pages(doc), url)
        finally:
            doc.close()
