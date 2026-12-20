"""Read public company rows, not notice boilerplate or contact-person identities."""
from collections import Counter
from datetime import date
from html.parser import HTMLParser
import re
import unicodedata

from ..enrichment.contacts import parse_email
from .cn_identity import credit_code, identity, match, phones

_YF_TITLE='云浮市具有资质的在产预拌混凝土搅拌站名单'
_ZJ_TITLE='湛江市取得预拌混凝土专业承包资质企业名单'
_DATE=re.compile(r'(20\d\d)年(\d{1,2})月(\d{1,2})日')
_NONBUSINESS=re.compile(r'私人|私用|个人|监管|举报|投诉|监督|主管部门|政府|住建局|发证机关|负责人|法人电话|代表人|传真')
_INACTIVE=re.compile(r'已撤销|已被撤销|已注销|已吊销|停产|暂停生产|已关闭|已关停|已取消|仅经销|仅施工|仅销售')
_ENDINGS=('公司','厂','合作社','集团','站','中心','合伙企业')


def _clean(value):
    if isinstance(value,float) and value.is_integer():
        value=int(value)
    return ' '.join(str(value or '').replace('\u3000',' ').split())


def _key(value):
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',_clean(value)))


def _stamp(text):
    part=_DATE.search(_key(text))
    return date(*map(int,part.groups())).isoformat() if part else ''


class _Tables(HTMLParser):
    """Recover rows even when the publication template wraps the list in a layout table."""
    def __init__(self,raw):
        super().__init__()
        self.parts=[]
        self.tables=[]
        self.stack=[]
        self.feed(raw.decode('utf-8-sig'))
        self.close()

    def handle_starttag(self,tag,attrs):
        if tag=='table':
            self.stack.append([])
        elif self.stack:
            table=self.stack[-1]
            if tag=='tr':
                table.append([])
            elif tag in ('td','th') and table:
                table[-1].append('')
            elif tag in ('br','p') and table and table[-1]:
                table[-1][-1]+=' '

    def handle_endtag(self,tag):
        if tag=='table' and self.stack:
            self.tables.append(self.stack.pop())

    def handle_data(self,value):
        self.parts.append(value)
        if self.stack and self.stack[-1] and self.stack[-1][-1]:
            self.stack[-1][-1][-1]+=value


def _header(table):
    for i,row in enumerate(table[:10]):
        columns={_key(value):j for j,value in enumerate(row)}
        if '序号' in columns and '企业名称' in columns:
            return i,columns
    raise ValueError('company table missing')


def _business_contact(value,area):
    # Public contact numbers in an enterprise row are published for that enterprise.
    # Keep no contact-person name. Never scrape a footer, a separate person column or a regulator.
    if _NONBUSINESS.search(value):
        return []
    return phones(value,area)


def rows_for(channel,stamp,table):
    first,columns=_header(table)
    active=channel=='yf_active'
    if not active and (channel not in ('zj_xls','zj_history') or not stamp):
        raise ValueError('unverified edition')
    addr='地址' if active else '详细地址'
    tel='联系电话' if active else '联系人及联系电话'
    required={addr,tel} if active else {addr,tel,'行政区域','资质类别及等级'}
    if not required<=columns.keys():
        raise ValueError('unexpected government columns')
    rows=[]
    seen=set()
    for cells in table[first+1:]:
        def field(name):
            index=columns.get(name)
            return _clean(cells[index]) if index is not None and index<len(cells) else ''
        number=field('序号')
        if not number and not field('企业名称'):
            continue
        if not re.fullmatch(r'[1-9][0-9]{0,4}',number) or number in seen:
            raise ValueError('damaged record boundaries')
        seen.add(number)
        name=field('企业名称')
        business='在产预拌混凝土搅拌站' if active else field('资质类别及等级')
        remarks=field('备注')
        approved=(active or '预拌混凝土专业承包' in _key(business)) and not _INACTIVE.search(remarks+business)
        former=remarks[1:].strip() if remarks.startswith('原') and remarks.endswith('公司') else ''
        addresses=field(addr)
        contact=_business_contact(field(tel),'0766' if active else '0759')
        email=field('企业邮箱') or field('电子邮箱')
        email=(parse_email(email).normalized or '') if email and not _NONBUSINESS.search(email) else ''
        rows.append(dict(channel=channel,stamp=stamp,number=int(number),name=name,address=addresses,
                         address_type='名录所列地址' if active else '名录详细地址',area=field('行政区域'),
                         business=business,qualified=bool(approved),former=former,uscc=credit_code(field('统一社会信用代码')),
                         phone=contact[0] if contact else '',phones=contact,email=email))
    if not rows or sorted(seen,key=int)!=[str(i+1) for i in range(len(rows))]:
        raise ValueError('incomplete table')
    return rows


def extract(channel,raw):
    if channel=='zj_xls':
        import xlrd
        if not raw.startswith(bytes.fromhex('d0cf11e0a1b11ae1')):
            raise ValueError('not legacy Excel')
        try:
            with xlrd.open_workbook(file_contents=raw,on_demand=True) as book:
                if book.nsheets!=1:
                    raise ValueError('unexpected sheets')
                sheet=book.sheet_by_index(0)
                if not (3<=sheet.nrows<=10000 and 6<=sheet.ncols<=40):
                    raise ValueError('unexpected sheet dimensions')
                title=_key(sheet.cell_value(0,0))
                if _ZJ_TITLE not in title or _stamp(title)!='2026-07-03':
                    raise ValueError('unexpected edition')
                return rows_for(channel,_stamp(title),[sheet.row_values(i) for i in range(sheet.nrows)])
        except (xlrd.XLRDError,xlrd.compdoc.CompDocError,IndexError,AssertionError) as exc:
            raise ValueError('invalid workbook') from exc
    document=_Tables(raw)
    title=_key(''.join(document.parts))
    if channel=='zj_notice':
        if '预拌混凝土专业承包资质企业名单' not in title or '2026年7月3日' not in title:
            raise ValueError('wrong notice')
        return []
    expected=_YF_TITLE if channel=='yf_active' else _ZJ_TITLE
    if expected not in title:
        raise ValueError('unexpected industry')
    tables=[]
    for table in document.tables:
        try:
            index,_=_header(table)
        except ValueError:
            continue
        stamp=_stamp(''.join(''.join(x) for x in table[:index]))
        if not stamp and channel=='yf_active':
            stamp=_stamp(title)
        tables.append(rows_for(channel,stamp,table))
    if len(tables)!=1:
        raise ValueError('ambiguous table')
    return tables[0]


def _area(value):
    return _key(value).rstrip('市区县')


def _same_address(left,right):
    a,b=(_key(x['address']) for x in (left,right))
    return len(a)>=8 and a==b


def _history_link(current,old):
    """Same publisher, district and qualification. Do not transfer a phone on a name alone."""
    if current['uscc'] and old['uscc']:
        return 'code' if current['uscc']==old['uscc'] else None
    if not _area(current['area']) or _area(current['area'])!=_area(old['area']):
        return None
    name,prior=_key(current['name']),_key(old['name'])
    if not name or not prior:
        return None
    if name==prior:
        return 'same_name'
    if _key(current['former'])==prior:
        return 'renamed'
    if not _same_address(current,old):
        return None
    if prior.startswith(name+'(') and prior.endswith('公司)') and name.endswith('公司'):
        return 'annotated'
    if not prior.endswith('有限公司'):
        return None
    if name==prior.removesuffix('有限公司') or name==prior.removesuffix('有限公司')+'有限':
        return 'truncated'
    if name.endswith('公司') and name==prior.removesuffix('有限公司')+'公司':
        return 'short_form'
    if (name.endswith('有限') and current['phone'] and current['phone']==old['phone']
            and name.replace('湛江市','湛江',1)+'公司'==prior):
        return 'truncated'
    return None


def _release(row,links,sources):
    current=dict(row)
    tags=[]
    if row['channel']=='yf_active':
        credit='云浮市住房和城乡建设局 · 在产搅拌站公示'
        tags.append('公告时列为在产，不代表实时生产状态')
        label='预拌混凝土搅拌站'
    else:
        credit='湛江市住房和城乡建设局 · 预拌混凝土资质名录'
        tags.append('专业承包资质登记，未核实实际在产')
        label='预拌混凝土专业承包资质企业'
    origin=row.get('publication',row['channel'])
    url=sources.get(origin,origin)
    urls=[url]
    stamps=[origin]
    contact_url=url
    if links:
        old,why=links[0]
        if why=='truncated':
            current['name']=old['name']
            tags.append('企业全称据同址历史名录补齐')
        if why=='renamed':
            tags.append('名录注明原名为'+row['former'])
        # An older number may fill a missing/invalid cell only on a strong identity match.
        if (not row['phone'] and old['phone'] and old['qualified'] and
                (why=='code' or why=='same_name' and _same_address(row,old))):
            current['phone']=old['phone']
            current['phones']=old['phones']
            contact_url=sources.get(old['channel'],old['channel'])
            tags.append('联系电话取自'+old['stamp']+'历史公示，尚未验证接通')
        if current['phone']!=row['phone'] or why=='truncated':
            urls.append(sources.get(old['channel'],old['channel']))
            stamps.append(old['channel'])
    if (not current['name'].endswith(_ENDINGS) or not current['address'].strip(' -—/，。无')
            or not (current['phone'] or current['email'])):
        return None
    if row['stamp']:
        tags.insert(0,row['stamp'])
    if row['channel']=='zj_xls':
        tags.append('企业条目公示联系电话，未核实为总机')
    key=identity(current['name'],current['uscc'])
    return dict(enterprise_id=key,country_code='CN',name=current['name'],uscc=current['uscc'],
                address=current['address'],address_type=current['address_type'],sites=[],phone=current['phone'],
                phones=current['phones'],email=current['email'],company_type=label,product=row['business'],
                evidence_type=' · '.join(tags),segments=['mix'],attribution=credit,source=url,sources=urls,
                field_sources={'phone':contact_url} if current['phone'] else {},expiry='',channels=stamps,
                source_row=row['number'],as_of=row['stamp'])


def combine(before,row):
    """Merge corroborated sites without turning other offices into factory addresses."""
    result=dict(before)
    result['sources']=list(dict.fromkeys(before['sources']+row['sources']))
    result['channels']=list(dict.fromkeys(before['channels']+row['channels']))
    result['phones']=list(dict.fromkeys(before['phones']+row['phones']))
    if before['address']!=row['address'] or before.get('sites') or row.get('sites'):
        result['sites']=list(dict.fromkeys([before['address'],*before['sites'],row['address'],*row['sites']]))
    for field in ('phone','email','uscc'):
        if not result.get(field) and row.get(field):
            result[field]=row[field]
    return result


def resolve(observations,sources=None):
    """Current lists are the candidate set; the previous edition is corroboration only."""
    sources=sources or {}
    history=[r for r in observations if r['channel']=='zj_history']
    primary=sorted((r for r in observations if r['channel']!='zj_history'),key=lambda r:(r['channel'],r['number']))
    linked=set()
    companies={}
    stats=dict(records=len(observations),duplicates=0,review=0,excluded=0,history_only=0,
               supplemented=0,names_completed=0,renamed=0,current=len(primary))
    for row in primary:
        links=[]
        if row['channel']=='zj_xls':
            links=[(old,why) for old in history if old['number'] not in linked and (why:=_history_link(row,old))]
            if len(links)==1:
                old,reason=links[0]
                linked.add(old['number'])
                stats['duplicates']+=1
                stats['renamed']+=int(reason=='renamed')
            else:
                links=[]
        if not row['qualified']:
            stats['excluded']+=1
            continue
        ready=_release(row,links,sources)
        if not ready:
            stats['review']+=1
            continue
        stats['supplemented']+=int(bool(ready['phone'] and not row['phone']))
        stats['names_completed']+=int(ready['name']!=row['name'])
        eid=match(ready,companies.values())
        if eid=='review':
            stats['review']+=1
        elif eid:
            companies[eid]=combine(companies[eid],ready)
            stats['duplicates']+=1
        else:
            companies[ready['enterprise_id']]=ready
    stats['history_only']=len(history)-len(linked)
    stats['review']+=stats['history_only']
    stats['by_channel']=dict(Counter(r['channel'] for r in observations))
    stats['shared_numbers']=sum(n>1 for n in Counter(row['phone'] for row in companies.values() if row['phone']).values())
    return list(companies.values()),stats
