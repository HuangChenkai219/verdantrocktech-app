"""Data-minimised evidence from reviewed Guangdong lists and first-party contact pages."""
from datetime import date
from hashlib import sha256
import re
from urllib.parse import urlsplit

from .china import _key
from .cn_identity import phones,credit_code,match
from . import gd_six as gd
from .gd_tables import office_table
from ..enrichment.contacts import parse_email


# Only explicitly named, official releases. The reporting jurisdiction is not
# necessarily the plant location (including suppliers registered across town).
PUBLICATIONS={
    'gd_awards':('https://www.gdc-c.com/list_1/1948.html',
                  '省预拌混凝土行业协会检验能力大对比优胜单位名单','mix','2025-09-23'),
    'gd_green':('https://gdc-c.com/static/upload/file/20240710/1720578200466922.pdf',
                '广东省预拌混凝土行业协会绿色生产达标名单','mix',''),
    'gz_green':('https://zfcj.gz.gov.cn/attachment/7/7406/7406455/2575769.pdf',
                '广州住建绿色生产达标名单','mix','2018-05-01'),
    'zh_mortar_list':('https://zjj.zhuhai.gov.cn/attachment/0/411/411169/3822996.xlsx',
                '珠海住建预拌砂浆备案名录','mortar','2025-08-08'),
    'zh_mix_check':('https://zjj.zhuhai.gov.cn/attachment/0/388/388330/3729203.doc',
                '珠海住建预拌混凝土资质及备案动态核查','mix','2024-10-14'),
    'zh_mortar_check':('https://zjj.zhuhai.gov.cn/attachment/0/388/388331/3729203.doc',
                '珠海住建预拌砂浆备案动态核查','mortar','2024-10-14'),
    'zs_mix_list':('https://jsj.zs.gov.cn/attachment/0/386/386604/1923194.doc',
                '中山住建预拌混凝土生产企业名录','mix','2021-04-06'),
}
AUTOMATIC=('zh_mortar_list','zh_mix_check','zh_mortar_check','zs_mix_list')
WEB_SITES={
    'fs_meitong':('https://www.meitongjc.com/coastal-uhpc-salt-spray.html','foshan','佛山市美砼建筑装饰工程有限公司','precast'),
    'fs_langhui':('https://gdlanghui.com/about_22/','foshan','广东朗辉建材科技有限公司','precast'),
    'gz_nanzhu':('https://www.gdnanzhu.com/col.jsp?id=101','guangzhou','南珠建材(广州)有限公司','spun'),
    'gz_guangjian':('https://www.gz-guangjian.com/','guangzhou','广州市广建水泥制品有限公司','precast'),
    'gd_yuegou':('https://www.gdyuegou.com/index.php?a=index&aid=127&c=View&m=home','foshan','广东粤构新型建材产业有限公司','spun'),
    'gz_yuewei':('https://www.gzywjc.com/contact-60-1.html','guangzhou','广州跃威建筑材料有限公司','precast'),
    'gz_dalong':('https://www.gzdalong.com/','guangzhou','广州市大隆建材有限公司','mortar'),
    'fs_juyi':('https://juyizp.com/zh','foshan','佛山市钜益水泥制品有限公司','precast'),
    'gz_dongkai':('https://www.gddkxc.com/h-col-133.html','guangzhou','广东东开新材料科技有限公司','mortar'),
}
# A second, exact page is required when a contact page alone lacks business detail.
BUSINESS={'fs_langhui':'https://gdlanghui.com/','gz_yuewei':'https://www.gzywjc.com/','gz_dongkai':'https://www.gddkxc.com/h-col-101.html'}
PROFILE={**gd.OFFICIAL,**WEB_SITES}
ONLINE_SITES=('fs_juyi','fs_meitong')
SCOPE={url for url,_,_,_ in PUBLICATIONS.values()}|{s[0] for s in WEB_SITES.values()}|set(BUSINESS.values())
STAMP=re.compile(r'(20\d\d)年(\d{1,2})月(\d{1,2})日')


def stamp(value):
    m=STAMP.fullmatch(value)
    if not m:raise ValueError('missing evidence date')
    return date(*map(int,m.groups())).isoformat()


def approved_proof(key,city,name,n,*,evidence_date='',address='',expiry='',state='',indexed=False):
    url,publisher,segment,issued=PUBLICATIONS[key]
    if (city not in gd.CITIES or not isinstance(name,str) or not 1<=n<=5000 or
            not re.fullmatch(r'[\u3400-\u9fff\w·()&\-]{4,100}',_key(name)) or not ('公司' in name or name.endswith('厂'))):
        raise ValueError('unbound public enterprise')
    if address and not gd.in_city(city,address):raise ValueError('unbound address')
    if not issued:issued=stamp(evidence_date)
    entry=gd.proof(key,city,name,segment,issued,n,source=url)
    entry.update(publisher=publisher,indexed=indexed)
    if address:entry.update(address=address,address_type='企业地址（历史名录）')
    if expiry:
        entry['certificate_end']=stamp(expiry)
        if entry['certificate_end']<issued:raise ValueError('inverted dates')
    if state in ('搬迁','停产','过期，技改中'):entry['caution']=state
    return entry


def indexed_pdf(key,rows):
    if key not in ('gd_green','gz_green'):raise ValueError('publication')
    seen=set()
    result=[]
    for n,area,name,classification,when,expiry,state in rows:
        if type(n) is not int or n in seen:raise ValueError('serial')
        seen.add(n)
        city=next((k for k,c in gd.CITIES.items() if c==area+'市'),None)
        if key=='gz_green':
            if city!='guangzhou' or n>92 or stamp(when)!='2018-05-01' or expiry or state not in ('','搬迁','停产'):
                raise ValueError('wrong Guangzhou release')
            if not re.fullmatch('南沙|花都|白云|增城|番禺|黄埔|从化|天河|荔湾|海珠',classification):
                raise ValueError('district')
        elif (n>515 or classification not in ('一星级','二星级','三星级') or not expiry
              or state not in ('','过期','过期，技改中','已申请复评，公示中')):
            raise ValueError('wrong provincial release')
        result.append(approved_proof(key,city,name,n,evidence_date=when,expiry=expiry,state=state,indexed=True))
    return result


def project_office(key,raw):
    """Allowlist the columns. Source workers never cache the original Office file."""
    if key not in AUTOMATIC:raise ValueError('release')
    rows=office_table(raw)
    header=next((i for i,c in enumerate(rows[:4]) if len(c)>=2 and _key(c[0])=='序号'
                 and _key(c[1]) in ('企业名称','名称')),None)
    if header is None:raise ValueError('missing name column')
    title=list(map(_key,rows[header]))
    addr={'zs_mix_list':3,'zh_mortar_list':2}.get(key)
    if addr and (len(title)<=addr or title[addr]!='企业地址'):raise ValueError('address column')
    values=[]
    for i,row in enumerate(rows[header+1:],header+2):
        if len(row)<2 or not re.fullmatch(r'\d{1,4}',_key(row[0])):continue
        fields=[[0,_key(row[0])],[1,_key(row[1])]]
        if addr and len(row)>addr and any(gd.in_city(c,row[addr]) for c in gd.CITIES):
            fields.append([addr,row[addr].strip()])
        if ('公司' in fields[1][1] or fields[1][1].endswith('厂')) and not gd._FORBIDDEN.search(fields[1][1]):
            values.append([i,fields])
    if not values:raise ValueError('empty table')
    return values


def office_proofs(key,lines,verified):
    """Use only a name and explicit municipality or a matching official address."""
    result=[]
    for _,pairs in lines:
        row=dict(pairs)
        name=_key(row.get(1))
        if not ('公司' in name or name.endswith('厂')) or not row.get(0,'').isdecimal():continue
        addr=row.get(2 if key=='zh_mortar_list' else 3,'') if key in ('zh_mortar_list','zs_mix_list') else ''
        by_address=[k for k in gd.CITIES if gd.in_city(k,addr)]
        if len(by_address)==1:city=by_address[0]
        elif key=='zh_mix_check':city='zhuhai'
        elif key=='zs_mix_list':city='zhongshan'
        elif key=='zh_mortar_list':continue
        else:
            # A Zhuhai filing by itself cannot put a site in Zhuhai.
            cities=verified.get(name,set())
            if len(cities)!=1:continue
            city=next(iter(cities))
        proof=approved_proof(key,city,name,int(row[0]),address=addr if by_address else '')
        result.append(proof)
        if by_address:verified.setdefault(name,set()).add(city)
    if not result:raise ValueError('no in-scope business rows')
    return result

# Classify a declared product, not broad "building materials" or downstream construction.
PRODUCTS=(
    ('spun',r'管桩|预应力混凝土桩|离心混凝土桩|水泥电杆'),
    ('precast',r'混凝土(?:制品|预制品|预制件|砌块|预制构件|管(?!桩)[材道]?|隔墙板|装饰制品|瓦|构件)|水泥(?:预)?制品|水泥预制件|砼(?:结构构件|构件|管材|梁板)|预制混凝土|预制钢筋混凝土|预制构件|GRC构件'),
    ('mortar',r'(?:干混|干粉|预拌|湿拌|特种|聚合物|水泥基|普通)?砂浆|水泥基自流平'),
    ('cement',r'水泥粉磨|水泥熟料|硅酸盐水泥|水泥(?:生产|制造|粉磨)'),
    ('mix',r'(?:预拌|预拌商品|商品|水泥|建筑|普通|路基)混凝土(?!外加剂|添加剂|助剂|机械|设备|搅拌机|制品|瓦|装饰制品|砌块|构件|管桩)|商品砼|预拌砼|混凝土的?(?:制造|生产|加工|搅拌加工)|(?<=生产)混凝土(?=$|[、,(])'),
)
OPERATES=re.compile('产销|制造|生产|搅拌加工|加工|制备|粉磨')
INVALID_TEXT=re.compile('查询受限|禁止访问|[.]{3}|…|登录后|个人电话|法定代表|联系人|@|https?://|[0-9]{10,}')


def declared_products(text):
    """Evidence must name both a manufacturing activity and a relevant product."""
    if not isinstance(text,str) or len(text)>1300 or INVALID_TEXT.search(text):return []
    result=[]
    for clause in re.split(r'[;；。！\n]',_key(text)):
        clause=re.sub(r'\(仅限于[^)]*\)','',clause)
        if not OPERATES.search(clause):continue
        clause=re.sub('(?:沥青|泡沫塑料)混凝土|混凝土(?:外加剂|添加剂|泵车|机械|设备|搅拌设备|搅拌机|搅拌车|运输车)|砂浆(?:外加剂|添加剂|设备|搅拌机)|生产设备','',clause)
        for label,rx in PRODUCTS:
            for m in re.finditer(rx,clause):
                left=clause[max(0,m.start()-18):m.start()]
                right=clause[m.end():m.end()+15]
                if re.match(r'(?:的)?(?:销售|代销|运输|批发|配送|工程施工|泵送|租赁|机械|搅拌设备|设备|原料|外加剂|添加剂|机组|机械设备|配件|搅拌机|搅拌车)',right):continue
                if re.search(r'销售(?:的)?[：:]?$',left) and not OPERATES.search(left+right):continue
                if (OPERATES.search(left+right+m[0]) and not re.search('仅销售|不含生产|不含加工|禁止生产|不得生产',clause)
                        and label not in result):
                    result.append(label)
    return result


def detail_url(url):
    return bool(re.fullmatch(r'https://(?:www|m)\.hunningtu\.com/h-pd-[1-9]\d{0,7}\.html',url))


def detail(item):
    url=item['url']
    name=_key(item['name'])
    city=item['city']
    if not detail_url(url) or city not in gd.CITIES or not gd._NAME.fullmatch(name):
        raise ValueError('detail identity')
    addresses=[]
    for key,kind in [('address','企业登记地址（行业目录）'),('site','企业联系地址（行业名录）')]:
        value=item[key].strip()
        primary,marker,factory=_key(value).partition('生产地址:')
        labelled=[(primary,kind),(factory,'生产地址（行业目录）')] if marker else [(value,kind)]
        for address,label in labelled:
            if (address and gd.in_city(city,address) and not INVALID_TEXT.search(address)
                    and len(address)<=146 and not re.search(r'经营范围|登记状态|法定代表|统一社会信用|联系方式',address)):
                if _key(address) not in {_key(a) for a,_ in addresses}:addresses.append((address,label))
    if not addresses:return None
    numbers,role=gd._contact(item['tel'],city)
    mail=parse_email(item['other']).normalized if item['other'] else ''
    if item['other'] and (not mail or 'hunningtu.com' in mail):mail=''
    uscc=credit_code(item['code'])
    products=declared_products(item['business'])
    if not (numbers or mail or uscc or products):return None
    a,t=addresses[0]
    return dict(kind='directory',indexed=True,name=name,city=city,number=1,source=url,
                phones=numbers,email=mail or '',role=role if numbers else '企业条目邮箱' if mail else '缺可核实联系方式',
                address=a,address_type=t,other_sites=addresses[1:],uscc=uscc,
                declared=products,segment=products[0] if products else None)


def first_party(key,page):
    url,city,name,category=PROFILE[key]
    lines=page['lines']
    if not 1<=len(lines)<=20 or any(len(t)>220 for t in lines):raise ValueError('source')
    text='\n'.join(lines)
    if _key(name) not in _key(text):raise ValueError('identity')
    label=page.get('type','企业联系地址（官网）')
    if label not in ('企业联系地址（官网）','生产地址','办公地址','工厂地址'):raise ValueError('address type')
    info=re.search(r'(?m)^(?:企业|联系|总部|工厂|生产|办公)?地址[：:]\s*([^\n]{8,128})$',text)
    if not info or not gd.in_city(city,info[1]) or INVALID_TEXT.search(info[1]):raise ValueError('address')
    if label in ('生产地址','工厂地址') and not info[0].startswith(label):raise ValueError('plant')
    number=re.search(r'(?m)^(?:企业|公司|联系|咨询|业务|办公|销售)?电话[：:]\s*([() （）/+、0-9\-]{7,33})$',text)
    nums=phones(number[1],gd.AREA[city]) if number else []
    email=re.search(r'(?im)^(?:公司|联系|电子)?邮箱[：:]\s*([\w.+-]+@[\w.-]+)$',text)
    mail=parse_email(email[1]).normalized if email else ''
    if not nums and not mail:raise ValueError('company contact')
    business=page.get('business','')
    if business and BUSINESS.get(key)!=business:raise ValueError('business source')
    if not any(category in declared_products(line) for line in lines if '地址' not in line) and not (
        key=='gd_yuegou' and 'PHC管桩' in text and '产品中心' in text or
        key=='fs_meitong' and 'GRC' in text and '工厂预制' in text):
        raise ValueError('company products')
    out=dict(city=city,name=name,source=url,address=info[1],address_type=label,number=1,phones=nums,
             email=mail or '',role='企业官网联系方式',kind='official',segment=category,indexed=True)
    if business:out['business_source']=business
    return out


def channel_for(url):
    return 'gd_index_'+sha256(url.encode()).hexdigest()[:24]


def extract_pages(payload):
    """Only fixed releases or previously identified business pages, with date and provenance."""
    if not 1<=len(payload['pages'])<=100:raise ValueError('pages')
    result=[]
    for page in payload['pages']:
        key=page.get('release')
        url=page['url']
        crawl=page['crawl']
        if not gd._dated(page) and crawl not in ('last year','this year'):raise ValueError('observation')
        if key=='gd_awards':
            if url!=PUBLICATIONS[key][0]:raise ValueError('publication url')
            rows=[]
            seen=set()
            for n,area,name in page['rows']:
                if type(n) is not int or n in seen or not 1<=n<=160:raise ValueError('wrong award list')
                seen.add(n)
                city=next((k for k,c in gd.CITIES.items() if c==area+'市'),None)
                entry=approved_proof(key,city,name,n,indexed=True)
                if n>=148:entry['segment']='mortar'
                rows.append(entry)
        elif key in ('gd_green','gz_green'):
            if url!=PUBLICATIONS[key][0]:raise ValueError('publication url')
            rows=indexed_pdf(key,page['rows'])
        elif key in PROFILE:
            if url!=PROFILE[key][0]:raise ValueError('company url')
            rows=[first_party(key,page)]
        elif detail_url(url):
            record=detail(page)
            rows=[record] if record else []
        else:
            if not isinstance(page['lines'],list) or not 0<len(page['lines'])<=250:raise ValueError('directory')
            rows=gd.directory_rows(url,page['lines'],indexed=True)
        for row in rows:
            row.update(channel=channel_for(url),observed=payload['observed'],crawl=crawl,indexed=True)
            result.append(row)
    return result

def online_company(channel,raw):
    if channel not in WEB_SITES:raise ValueError('unlisted company')
    url,city,name,segment=WEB_SITES[channel]
    parts=gd._Visible(raw).parts
    normalized=[re.sub(r'\s+',' ',v).strip() for v in parts]
    text='\n'.join(normalized)
    if name not in _key(text):raise ValueError('enterprise identity')
    product=next((v for v in normalized if len(v)<220 and segment in declared_products(v)
                  and not re.search(r'负责人|经理|联系人|电话|传真|微信|手机',v)),None)
    if not product and channel=='gd_yuegou' and 'PHC管桩' in text and '产品中心' in text:
        product='产品中心 PHC管桩'
    if not product and channel=='fs_meitong' and 'GRC' in text and '工厂预制' in text:
        product='GRC 工厂预制'
    if not product:raise ValueError('product role')
    address=re.search(r'(企业|联系|总部|工厂|生产|办公)?(?:地\s*址(?:/Add)?|\bAdd\b)\s*[:：]?\s*([^\n]{8,110})',text)
    if not address:raise ValueError('no address')
    addr=re.split(r'\s*(?:邮箱|电话|传真|网址|手机|E-?mail)[:：/]',address[2],maxsplit=1)[0].strip()
    if channel=='gz_nanzhu':
        extra=re.match(r'\s*(\d+号(?:自编之[一二三四])?)',text[address.end():])
        if extra:addr+=extra[1]
    if not gd.in_city(city,addr) or INVALID_TEXT.search(addr):raise ValueError('unsupported address')
    typ=address[1]+'地址' if address[1] in ('生产','工厂','办公') else '企业联系地址（官网）'
    phone=re.search(r'(?m)^\s*(?:(?:企业|公司|办公|销售|联系)?电\s*话|联系业务|业务咨询|全国业务热线|Tel)[:：\s]+\s*(\+?[\d\- ]{7,22})(?=\n|$)',text)
    email=re.search(r'(?im)(?:公司邮箱|电子邮箱|邮箱(?:/Mail)?|E-?mail)[:：\s]+\s*([\w.+-]+@[\w.-]+\.\w{2,12})(?:\s|$)',text)
    lines=[name,product,(typ if typ!='企业联系地址（官网）' else '联系地址')+'：'+addr]
    if phone:lines.append('公司电话：'+phone[1])
    if email:lines.append('公司邮箱：'+email[1])
    row=first_party(channel,dict(lines=lines,type=typ))
    row.update(channel=channel,indexed=False)
    return row

def indexed_source(url):
    return url in SCOPE or detail_url(url)


def _add_source(row,entry):
    for field,key in (('channels','channel'),('sources','source')):
        if entry[key] not in row[field]:row[field]=[*row[field],entry[key]]


def road_text(text):
    value=re.sub('街道(?:办事处|办)?|路口镇','',_key(text))
    return bool(re.search(r'[\u3400-\u9fffA-Za-z0-9]{2,}(?:路|街|巷|弄|道)|\d+[号栋幢室]|[A-Z]?\d+地块|[一二三四五六七八九十]+号',value))


def _same_area(a,b):
    # The street/local area is additional evidence. A city alone is insufficient.
    def terms(value):
        return {s for s in re.findall(r'[\u3400-\u9fff0-9]{2,13}(?:工业园区?|工业区|大道|公路|路|街道|街|镇|社区|村)',_key(value))
                if not s.endswith('市')}
    def local(value):
        return re.sub(r'^((中国)?广东省?)?[^市]{2,8}市','',_key(value))
    x,y=local(a),local(b)
    return any(t in y for t in terms(x)) or any(t in x for t in terms(y))


def enrich(row,entries):
    """Apply per-field evidence to a qualified company. Keep addresses labelled."""
    result=dict(row)
    sources=dict(row.get('field_sources',{}))
    codes=set()
    for entry in entries:
        if entry['city']!=next(k for k,c in gd.CITIES.items() if c==row['city']):continue
        is_listing=entry['kind'] in ('directory','official')
        if not entry.get('address') or entry.get('caution'):continue
        if not is_listing:
            same=any(_same_area(entry['address'],a) for a in [row['address'],*row['sites']])
        else:
            same=match(entry,[row])==row['enterprise_id']
        if not same:continue
        if entry.get('uscc') and credit_code(entry['uscc']):codes.add(entry['uscc'])
        if is_listing and entry.get('uscc') and len(codes)==1 and not result.get('uscc'):
            result['uscc']=entry['uscc']
            sources['uscc']=entry['source']
            _add_source(result,entry)
        if entry.get('declared') and is_listing:
            add=[s for s in entry['declared'] if s not in result['segments']]
            if add:
                result['segments']=[*result['segments'],*add]
                result['product']='、'.join(gd.LABELS[k] for k in result['segments'])
                _add_source(result,entry)
                if '企业详情登记' not in result['evidence_type']:
                    result['evidence_type']+=' · 企业详情登记的生产或加工业务，不代表当前在产'
        for addr,label in [(entry['address'],entry.get('address_type')),*entry.get('other_sites',[])]:
            if not label or not gd.in_city(entry['city'],addr) or not road_text(addr):continue
            if any(_key(addr)==_key(a) for a in [result['address'],*result['sites']]):continue
            if not is_listing and road_text(result['address']) and len(addr)<=len(result['address']):continue
            result['sites']=[*result['sites'],addr]
            result['site_types']={**result.get('site_types',{}),addr:label}
            sources.setdefault('address',entry['source'])
            _add_source(result,entry)
    if len(codes)>1:return None
    result['field_sources']=sources
    return result


def protect_previous(before,row):
    """Preserve existing identifiers, address roles, contacts, evidence and channel order."""
    if not before:return row
    if match(row,[before])!=before['enterprise_id']:return None
    if before.get('uscc') and row.get('uscc') and before['uscc']!=row['uscc']:return None
    if before.get('email') and row.get('email') and before['email'].lower()!=row['email'].lower():return None
    from .china import combine
    merged=combine(before,row)
    merged['sites']=[*before.get('sites',[])]
    for addr in [row['address'],*row.get('sites',[])]:
        if addr and road_text(addr) and all(_key(addr)!=_key(a) for a in [before['address'],*merged['sites']]):
            merged['sites'].append(addr)
            label=row.get('site_types',{}).get(addr) or (row['address_type'] if addr==row['address'] else '企业联系地址（行业名录）')
            merged['site_types']={**merged.get('site_types',{}),addr:label}
    if not before.get('website') and row.get('website') and row['website'] not in before['sources']:
        merged['website']=row['website']
    merged['segments']=list(dict.fromkeys(before['segments']+row['segments']))
    merged['product']='、'.join(gd.LABELS[s] for s in merged['segments'])
    if not any(merged.get(k)!=before.get(k) for k in ('phone','email','phones','uscc','website','sites','segments')):
        return before
    merged['field_sources']={**row.get('field_sources',{}),**before.get('field_sources',{})}
    if not merged.get('website'):merged['field_sources'].pop('website',None)
    for key in ('attribution','evidence_type'):
        sep='；' if key=='attribution' else ' · '
        merged[key]=sep.join(dict.fromkeys(before[key].split(sep)+row[key].split(sep)))
    return merged


def reconcile(records,known):
    """One count per exact city and legal name. Keep an incumbent on a new collision."""
    from collections import defaultdict
    groups=defaultdict(list)
    for item in records:groups[gd.CITIES[item['city']],_key(item['name'])].append(item)
    decisions={}
    rows,report=gd.resolve(records,outcomes=decisions)
    by_id={v['enterprise_id']:v for v in known}
    codes=defaultdict(set)
    for r in [*known,*records]:
        if r.get('uscc'):codes[r['uscc']].add(_key(r['name']))
    final={}
    conflicts=0
    for row in rows:
        old=by_id.get(row['enterprise_id'])
        candidate=enrich(row,groups[row['city'],_key(row['name'])])
        if candidate and candidate['uscc'] and len(codes[candidate['uscc']])>1:candidate=None
        selected=protect_previous(old,candidate) if candidate else None
        if selected:
            final[selected['enterprise_id']]=selected
        elif not old:
            stats=report['cities'][row['city']]
            stats['complete']-=1
            stats['phone']-=int(bool(row['phone']))
            stats['email']-=int(bool(row['email']))
            stats['review']+=1
            stats['reasons']['身份冲突待核']+=1
            key=next(k for k,c in gd.CITIES.items() if c==row['city'])
            decisions[key,_key(row['name'])]='身份冲突待核'
        else:
            final[old['enterprise_id']]=old
            conflicts+=1
    active_channels={x['channel'] for x in records}
    for old in known:
        if old['enterprise_id'] in final:continue
        key=next(k for k,c in gd.CITIES.items() if c==old['city'])
        cause=decisions.get((key,_key(old['name'])))
        if not cause or cause=='complete':continue
        if not set(old['channels'])<=active_channels:continue
        city=report['cities'][old['city']]
        city['excluded' if cause=='排除非目标业务' else 'review']-=1
        city['complete']+=1
        city['phone']+=int(bool(old['phone']))
        city['email']+=int(bool(old['email']))
        city['reasons'][cause]-=1
        decisions[key,_key(old['name'])]='complete'
        final[old['enterprise_id']]=old
        conflicts+=1
    for key in ('review','excluded'):report[key]=sum(c[key] for c in report['cities'].values())
    report['reasons']=dict(sum((c['reasons'] for c in report['cities'].values()),gd.Counter()))
    report['held']=conflicts
    return list(final.values()),report,decisions
