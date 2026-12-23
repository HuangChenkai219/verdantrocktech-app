"""Public Guangdong directories. Discovery is restricted to the six selected cities."""
from collections import Counter, defaultdict
from hashlib import sha256
from html.parser import HTMLParser
from urllib.parse import urlsplit
import re
import unicodedata

from .china import _Tables, _key, combine
from .cn_identity import phones, identity, match
from .target_markets import LABELS
from ..enrichment.contacts import parse_email

PROVIDER = 'cn_gd_six'
CITIES = dict(zhuhai='珠海市', shenzhen='深圳市', guangzhou='广州市',
              foshan='佛山市', zhongshan='中山市', yangjiang='阳江市')
MODULES = dict(zhuhai=427, shenzhen=424, guangzhou=425, foshan=429, zhongshan=858, yangjiang=440)
OLD_MODULES = dict(zhuhai=380, shenzhen=369, guangzhou=378, foshan=392, zhongshan=409)
AREA = dict(zhuhai='0756', shenzhen='0755', guangzhou='020',
            foshan='0757', zhongshan='0760', yangjiang='0662')


def public_list(city, page):
    if city not in CITIES or type(page) is not int or not 1 <= page <= 100:
        raise ValueError('page')
    url = f'https://www.hunningtu.com/{city}.html'
    if city=='zhuhai' and page==1:
        return url
    if city not in MODULES:
        raise ValueError('unverified pagination')
    return f'{url}?m{MODULES[city]}pageno={page}'


SEEDS = {
    'association': 'https://www.gdc-c.com/list_1/2115.html',
    **{f'{city}_{page}': public_list(city, page) for city, page in [
        ('zhuhai',1), ('shenzhen',3), ('guangzhou',5), ('foshan',1),
        ('zhongshan',11), ('yangjiang',3), ('guangzhou',6)]},
    'zs_check': 'https://jsj.zs.gov.cn/zwgk/gggs/content/post_2467069.html',
    'sz_notice': 'https://zjj.sz.gov.cn/ztfw/gcjs/zjxx/ybhnt/index.html',
    'sz_directory': 'https://construct.zjj.sz.gov.cn/ybhntgl/webEnterpriseList.html',
}

# Verified publisher / legal entity associations. Every page must independently
# identify that entity, its local address, business and its own contact fields.
OFFICIAL = {
    'yidongyang': ('https://www.szytyo.com/', 'shenzhen', '深圳市亿东阳建材有限公司', 'mortar'),
    'hengjia': ('https://www.yjhjjc.com/', 'yangjiang', '广东恒佳建材股份有限公司', 'mix'),
    'anji': ('https://www.gz-anji.com/list/1/1/', 'guangzhou', '广州安基水泥制品有限公司', 'precast'),
    'dongkai': ('https://www.gddkxc.com/h-col-101.html', 'guangzhou', '广东东开新材料科技有限公司', 'mortar'),
    'sanhe_profile': ('https://www.sanhepile.com/', 'zhongshan', '广东三和管桩股份有限公司', 'spun'),
}


_DISTRICTS = dict(zhuhai='香洲区|金湾区|斗门区|横琴新区',shenzhen='福田区|罗湖区|龙岗区|宝安区|坪山区|盐田区|深汕特别合作区',
                 guangzhou='越秀区|海珠区|天河区|白云区|番禺区|从化区|增城[区市]|花都区|南沙区|黄埔区|荔湾区',
                 foshan='顺德区|禅城区|高明区|南海区|三水区',zhongshan='火炬开发区|小榄镇|坦洲镇|东凤镇|南头镇|神湾镇',
                 yangjiang='阳春市|阳西县|阳东[县区]|江城区|海陵岛')
_FORBIDDEN = re.compile(r'对接|助理|平台|网站|本站|客服|热线|监管|政府|局电话|个人|私人|投诉|举报|监督|负责|联系人|经理|法定|传真|微信|深圳混凝土|混凝土网|泵车租赁')
_OUTSIDE = re.compile(r'运输|物流|租赁|泵车|泵送|机械|设备|检测|咨询|劳务|施工|工程服务|维修|货运|经销|贸易|外加剂|速凝剂|添加剂|搅拌车|罐车|沥青|配送|供应链|切割|钻切|防护工程|密封材料')
_NAME = re.compile(r'[\u3400-\u9fffA-Za-z0-9·（）()&\-]{4,90}(?:公司|厂|站|中心|集团|合伙企业)(?:\([一二三四五六七八九十\d]+站\))?')
_LINE = re.compile(r'(.+?)\s*电话\s*:\s*(.*?)\s*地址\s*:\s*(.*)')
_ALLOWED_NOTE = re.compile(r'^(?:地图电话|互联网|已核实|生产调度|调度电话|调度|总机|办公电话|公司电话|销售电话|商品砼|透水砼)?$')


def directory_city(url):
    # Shenzhen publishes its district navigation below /shenzhen/; never
    # accept a search, member link or arbitrary module/query string.
    sz=re.fullmatch(r'https://www\.hunningtu\.com/shenzhen/(baoan|longgang|nanshan|luohu|longhua|guangming|futian|yantian|pingshan|dapeng)\.html(?:\?m(9\d{2})pageno=([1-9]\d?))?',url)
    if sz:return 'shenzhen'
    districts=('yangjiang-jiangcheng','yangjiang-yangdong','guangzhou-nansha',
               'guangzhou-zengcheng','foshan-shunde')
    for path in (*CITIES,*districts):
        if url==f'https://m.hunningtu.com/{path}.html':
            return path.split('-')[0]
    if url in {f'https://www.hunningtu.com/{d}.html' for d in districts}:
        return url.split('/')[-1].split('-')[0]
    if url=='https://www.hunningtu.com/guangzhou-zengcheng.html?m557pageno=2':
        return 'guangzhou'
    if url=='https://www.hunningtu.com/zhongshan.html?m870pageno=1':
        return 'zhongshan'
    parts=urlsplit(url)
    city=parts.path.removeprefix('/').removesuffix('.html')
    if city not in CITIES:
        raise ValueError('city')
    base=f'https://www.hunningtu.com/{city}.html'
    if url==base:
        return city
    query=re.fullmatch(r'm(\d+)pageno=([1-9]\d?)',parts.query)
    if (not query or int(query[1]) not in (MODULES[city],OLD_MODULES.get(city))
            or url!=base+'?'+parts.query):
        raise ValueError('directory URL')
    return city


def index_city(url):
    for site,city,_,_ in OFFICIAL.values():
        if site==url:
            return city
    return directory_city(url)


def projection_key(url):
    index_city(url)
    return 'index_'+sha256(url.encode()).hexdigest()[:24]


def in_city(city,address):
    normalized=_key(address).removeprefix('中国').removeprefix('广东省').removeprefix('广东')
    return bool(re.match('(?:'+CITIES[city][:-1]+'市?|'+_DISTRICTS[city]+')', normalized)
                and len(normalized)>=8 and not re.search('暂无|待核|不详|登录|会员|\\*{2}|地址:|电话:',normalized))


def _contact(field,city):
    if _FORBIDDEN.search(field):
        return [],'平台或非企业电话'
    notes=re.findall(r'\(([^()]*)\)',field)
    if any(not _ALLOWED_NOTE.fullmatch(note) and not note.isdigit() for note in notes):
        return [],'归属待核'
    value=re.sub(r'\([^0-9()]*\)','',field).strip()
    if not re.fullmatch(r'[+0-9() /.,，、\-]+',value):
        return [],'缺可核实联系方式'
    numbers=phones(value,AREA[city])
    if not numbers:
        return [],'缺可核实联系方式'
    return numbers,'生产调度电话' if '调度' in field else '企业条目联系电话'


def directory_rows(url,lines,*,indexed):
    city=directory_city(url)
    channel=projection_key(url) if indexed else next(k for k,v in SEEDS.items() if v==url)
    rows=[]
    for line in lines:
        text=unicodedata.normalize('NFKC',line).strip().removeprefix('〖未入驻〗').strip()
        item=_LINE.fullmatch(text)
        if not item or re.search(r'\.\.\.|…',text) or len(text)>410:
            continue
        name,field,address=item.groups()
        name=_key(name)
        if '联系人' in name or '联系人' in address:
            raise ValueError('corrupt record boundary')
        if not name or not address or '电话:' in address or '地址:' in address:
            continue
        numbers,role=_contact(field,city)
        address_type=('注册地址' if '住所申报' in address or '注册地址' in address else
                      '办公地址' if '办公地址' in address else '企业联系地址（行业名录）')
        rows.append(dict(city=city,name=name,address=address.strip(),address_type=address_type,
                         phones=numbers,role=role,source=url,channel=channel,indexed=indexed,
                         kind='directory',number=len(rows)+1))
    if not rows:
        raise ValueError('no public enterprise records')
    return rows


def proof(channel,city,name,segment,stamp,number,*,source=None):
    return dict(city=city,name=_key(name),kind='proof',channel=channel,
                source=source or SEEDS[channel],segment=segment,stamp=stamp,number=number)


class _Visible(HTMLParser):
    def __init__(self,raw):
        super().__init__()
        self.parts=[]
        self.skip=0
        self.feed(raw.decode('utf-8-sig'))
        self.close()

    def handle_starttag(self,tag,attrs):
        if tag in ('style','script','noscript','form'):
            self.skip+=1

    def handle_endtag(self,tag):
        if tag in ('style','script','noscript','form') and self.skip:
            self.skip-=1

    def handle_data(self,value):
        if not self.skip and value.strip():
            self.parts.append(value.strip())


def _company_page(channel,raw):
    return _corporate_fields(channel,_Visible(raw).parts)


def _corporate_fields(channel,lines):
    url,city,name,segment=OFFICIAL[channel]
    parts=[unicodedata.normalize('NFKC',v).strip() for v in lines]
    whole=_key(' '.join(parts))
    domain={'mortar':'砂浆','mix':'商品混凝土|预拌混凝土','spun':'管桩',
            'precast':'预制构件|水泥制品|混凝土制品'}
    if (_key(name) not in whole or not re.search(domain[segment],whole)
            or not re.search('生产|加工|制造|搅拌主机|生产线',whole)):
        raise ValueError('missing first party business proof')
    text='\n'.join(parts)
    address=re.search(r'(?:联系|企业|公司|生产|总部)?地\s*址\s*[:：]\s*([^\n]{8,110})',text)
    if not address or not in_city(city,address[1]):
        raise ValueError('unconfirmed company location')
    label='生产地址' if address[0].startswith('生产') else '企业联系地址（官网）'
    tel=re.search(r'(?:^|\n)\s*(?:公司|企业|办公|咨询|联系|销售)?电\s*话\s*:\s*(0\d{2,3}[- ]?\d{7,8})\b',text)
    numbers=phones(tel[1]) if tel else []
    email=re.search(r'(?im)^(?:公司邮箱|电子邮箱|联系邮箱|邮箱|E-?mail)\s*:\s*([\w.+-]+@[\w.-]+)',text)
    return [dict(city=city,name=name,address=address[1].strip(),address_type=label,number=1,
                 phones=numbers,email=(parse_email(email[1]).normalized or '') if email else '',
                 role='企业官网联系方式',segment=segment,source=url,channel=channel,indexed=False,kind='official')]


def parse_public(channel,raw):
    if channel in OFFICIAL:
        return _company_page(channel,raw)
    if channel=='zs_check':
        page=_Tables(raw)
        if '中山市2024年预拌混凝土生产企业质量检查情况表' not in _key(''.join(page.parts)):
            raise ValueError('wrong bulletin')
        for table in page.tables:
            for pos,row in enumerate(table):
                if list(map(_key,row[:2]))!=['序号','受检单位名称']:
                    continue
                result=[]
                for r in table[pos+1:]:
                    if len(r)<2 or not _key(r[0]).isdigit():
                        continue
                    if int(r[0])!=len(result)+1 or not _key(r[1]):
                        raise ValueError('broken sequence')
                    result.append(proof(channel,'zhongshan',r[1],'mix','2024-11-29',int(r[0])))
                if result:
                    return result
        raise ValueError('company column')
    if channel not in SEEDS or channel.split('_')[0] not in CITIES:
        raise ValueError('unsupported response')
    parts=_Visible(raw).parts
    # List markup separates company names, phone labels and address fields.
    lines=[]
    for i,part in enumerate(parts):
        if not i or not re.match(r'电话\s*[:：]',part):
            continue
        tail=parts[i:i+7]
        end=next((j for j,v in enumerate(tail) if re.match(r'地址\s*[:：]',v)),None)
        if end is None:
            continue
        stop=end+1+(len(tail[end].rstrip('：: '))==2)
        lines.append(' '.join([parts[i-1],*tail[:stop]]))
    return directory_rows(SEEDS[channel],lines,indexed=False)


def _segment(name):
    if re.search('管桩|离心桩|预应力桩|电杆',name):
        return 'spun'
    if re.search('预制|构件|水泥制品|混凝土制品|混凝土管|砼制品|装配式混凝土',name):
        return 'precast'
    if re.search('砂浆|干混|水泥基',name):
        return 'mortar'
    if re.search('水泥厂|水泥粉磨|复合胶凝材料|水泥有限',name):
        return 'cement'
    if re.search('混凝土|商品砼|预拌砼',name):
        return 'mix'
    return None


def _business(row,proofs,shared):
    name=row['name']
    if not _NAME.fullmatch(name):
        return '主体名称待核',None
    production=bool(row.get('declared') or proofs or row['kind']=='official')
    if not production and (_OUTSIDE.search(name) or re.search('工程|管桩基础|输送泵|破碎|钻凿|拆除',name)):
        return '排除非目标业务',None
    if not in_city(row['city'],row['address']):
        return '地址或经营地待核',None
    official=row['kind']=='official'
    segment=row.get('segment') or _segment(name)
    if not segment and not proofs:
        return '业务证据不足',None
    email=row.get('email','')
    if not row['phones'] and not email:
        return row['role'],None
    nums=[n for n in row['phones'] if n not in shared]
    if not nums and not email:
        return '多主体共用电话',None
    segments=list(dict.fromkeys(([_segment(name)] if _segment(name) else [])+
                                ([segment] if segment else [])+row.get('declared',[])+[p['segment'] for p in proofs]))
    credit=['企业官网' if official else '中国混凝土网 · '+CITIES[row['city']]+'公开行业目录']
    details=[row['role'],'接通情况未验证']
    if row['indexed']:
        details.append('公开索引留存 '+row.get('observed',''))
    if row.get('declared'):
        details.append('企业详情登记的生产或加工业务，不代表当前在产')
    for p in proofs:
        source=p.get('publisher') or ('中山市住房和城乡建设局质量检查' if p['channel']=='zs_check' else
                '广东省预拌混凝土行业协会检验能力大对比' if p['channel'].startswith('association') else
                '深圳市住房和建设局生产企业名录')
        credit.append(source)
        note='（历史业务依据）'
        if p.get('publisher'):
            note='（历史业务依据，不代表当前在产'
            if p.get('indexed'):note+='，公开索引'
            note+=f"，第{p['number']}项"
            if p.get('certificate_end'):note+='，原到期日 '+p['certificate_end']
            note+='）'
        details.append(f"{p['stamp']} {source}{note}")
    evidence=[row,*proofs]
    email_page=row.get('email_source',row['source'])
    result=dict(enterprise_id=identity(name),country_code='CN',name=name,uscc='',
                address=row['address'],address_type=row['address_type'],sites=[],phones=nums,
                phone=nums[0] if nums else '',email=email,segments=segments,
                product='、'.join(LABELS[s] for s in segments),
                company_type=LABELS[segments[0]]+('（企业官网）' if official else '（行业名录）'),
                evidence_type=' · '.join(details),attribution='；'.join(dict.fromkeys(credit)),
                source=row['source'],sources=list(dict.fromkeys([x['source'] for x in evidence]+[email_page])),
                field_sources={k:link for k,link,v in [('phone',row['source'],nums),('email',email_page,email)] if v},
                expiry='',source_row=row['number'],
                as_of=row.get('observed',''),channels=list(dict.fromkeys(x['channel'] for x in evidence)),
                province='广东省',city=CITIES[row['city']],cities=[CITIES[row['city']]])
    if official:
        result['website']=row['source']
        result['field_sources']['website']=row['source']
        if row.get('business_source'):
            result['sources']=list(dict.fromkeys([*result['sources'],row['business_source']]))
    return '',result


def resolve(observations,*,outcomes=None):
    """Count source observations separately from unique legal entities per city."""
    owners=defaultdict(set)
    groups=defaultdict(list)
    cities={label:dict(records=0,companies=0,matched=0,complete=0,review=0,excluded=0,
                       phone=0,email=0,added=0,enriched=0,existing=0,reasons=Counter(),
                       online_rows=0,indexed_rows=0) for label in CITIES.values()}
    for row in observations:
        name=_key(row['name'])
        groups[(row['city'],name)].append(row)
        stats=cities[CITIES[row['city']]]
        stats['records']+=1
        stats['indexed_rows' if row.get('indexed') else 'online_rows']+=1
        for n in row.get('phones',[]):
            owners[n].add(name)
    shared={n for n,names in owners.items() if len(names)>1}
    released={}
    rejected=Counter()
    for (city,name),records in sorted(groups.items()):
        stats=cities[CITIES[city]]
        stats['companies']+=1
        proofs=[x for x in records if x['kind']=='proof' and not x.get('caution')]
        listings=[x for x in records if x['kind'] in ('directory','official')]
        # An exact legal entity also needs local address and business context.
        corroborated=bool(proofs and _NAME.fullmatch(name) and not re.search('沥青|运输|租赁|机械|切割|检测',name)
                          and any(in_city(city,x['address']) for x in listings))
        stats['matched']+=int(corroborated)
        candidates=[]
        why=''
        for item in listings:
            if any(p.get('caution') in ('停产','搬迁') for p in records) and not (
                corroborated or item.get('declared') or item['kind']=='official'):
                why='历史停产或搬迁需核对'
                continue
            reason,row=_business(item,proofs if corroborated else [],shared)
            if row:
                candidates.append(row)
            elif not why:
                why=reason
        if candidates:
            companies={x['source'] for x in listings if x['kind']=='official'}
            candidates.sort(key=lambda x:(x['source'] not in companies,x['source'],x['address'],x['phone']))
            picked=candidates[0]
            for other in candidates[1:]:
                if match(other,[picked])!=picked['enterprise_id']:
                    picked=None
                    why='同名异址异号待核'
                    break
                if not corroborated and (picked['source'] in companies)!=(other['source'] in companies):
                    stats['matched']+=1
                    corroborated=True
                    picked['attribution']+='；'+other['attribution']
                picked=combine(picked,other)
                picked['field_sources']={**other['field_sources'],**picked['field_sources']}
                picked['segments']=list(dict.fromkeys(picked['segments']+other['segments']))
                picked['product']='、'.join(LABELS[s] for s in picked['segments'])
            if picked:
                key=picked['enterprise_id']
                if key not in released:
                    released[key]=picked
                elif match(picked,[released[key]])==key:
                    merged=combine(released[key],picked)
                    merged['cities']=list(dict.fromkeys(merged['cities']+picked['cities']))
                    released[key]=merged
                else:
                    why='跨市同名待核'
                    picked=None
            if picked:
                if outcomes is not None:outcomes[(city,name)]='complete'
                stats['complete']+=1
                stats['phone']+=int(bool(picked['phone']))
                stats['email']+=int(bool(picked['email']))
                continue
        why=why or '缺企业地址及电话'
        if outcomes is not None:outcomes[(city,name)]=why
        rejected[why]+=1
        stats['reasons'][why]+=1
        stats['excluded' if why=='排除非目标业务' else 'review']+=1
    report=dict(records=len(observations),duplicates=len(observations)-len(groups),
                review=sum(s['review'] for s in cities.values()),excluded=sum(s['excluded'] for s in cities.values()),
                reasons=dict(rejected),cities=cities,shared_numbers=len(shared))
    return list(released.values()),report


CONTACT_PAGE='https://www.sanhepile.com/contact.html'


def _indexed_company(site,page):
    row=_corporate_fields(site,page['lines'])[0]
    row.update(indexed=True,channel=projection_key(page['url']))
    contact=page.get('contact')
    if contact:
        if site!='sanhe_profile' or contact.get('url')!=CONTACT_PAGE or not _dated(contact):
            raise ValueError('unlinked contact source')
        body='\n'.join(contact['lines'])
        email=re.search(r'联系邮箱\s*[:：]?\s*([\w.+-]+@sanhepile\.com)\b',body,re.I)
        if (_key(row['name']) not in _key(body) or _key(row['address']) not in _key(body)
                or not email or not row['phones'] or not any(n in phones(line)
                    for n in row['phones'] for line in contact['lines'] if re.fullmatch(r'0[\d -]{9,16}',line))):
            raise ValueError('inconsistent corporate contact identity')
        row['email']=parse_email(email[1]).normalized or ''
        if not row['email']:
            raise ValueError('invalid contact')
        row.update(email_source=CONTACT_PAGE,contact_crawl=contact['crawl'])
    return [row]


def _dated(page):
    return re.fullmatch(r'today|yesterday|last (?:week|month)|[0-9]+ (?:days?|weeks?|months?) ago',page['crawl'])


def archived_rows(payload):
    """Verified, dated public index excerpts only. These are never HTTP receipts."""
    from datetime import datetime, timezone
    stamp=datetime.strptime(payload['observed'],'%Y-%m-%d').replace(tzinfo=timezone.utc)
    pages=payload['pages']
    if not isinstance(pages,list) or not 0<len(pages)<=100:
        raise ValueError('page count')
    urls=set()
    rows=[]
    for page in pages:
        url=page['url']
        lines=page['lines']
        if (url in urls or not isinstance(lines,list) or not 0<len(lines)<=250 or
                not _dated(page)):
            raise ValueError('unverified index')
        urls.add(url)
        site=next((k for k,v in OFFICIAL.items() if v[0]==url),None)
        items=_indexed_company(site,page) if site else directory_rows(url,lines,indexed=True)
        rows.extend(dict(row,observed=payload['observed'],crawl=page['crawl']) for row in items)
    return stamp,rows
