"""MY product directory projection. Only explicit Malaysian manufacturers are eligible."""
from datetime import datetime
from html.parser import HTMLParser
import re

from ..cleaning import normalize_name, normalize_match_text
from ..enrichment.contacts import parse_email, parse_phone
from .contracts import stable_id

ORIGIN='https://www.myhijau.my/directory/'
GROUPS=('208','209','79','218','211')
from .target_markets import product_type, segments, certificate_status


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts=[]
        self.skip=0

    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','footer','noscript','nav'):
            self.skip+=1

    def handle_endtag(self,tag):
        if tag in ('script','style','footer','noscript','nav'):
            self.skip=max(0,self.skip-1)

    def handle_data(self,data):
        text=' '.join(data.split()).strip(' :')
        if not self.skip and text:
            self.parts.append(text)


def field(lines,label):
    for n,line in enumerate(lines[:-1]):
        if line.casefold()==label.casefold():
            return lines[n+1].strip()
    return ''


def phone(raw):
    val=re.sub(r'[\s().–—-]','',raw)
    if re.fullmatch(r'60\d{8,10}',val):
        val='+'+val
    elif re.fullmatch(r'1\d{8,9}',val):
        val='+60'+val
    parsed=parse_phone(val,'MY')
    if parsed.normalized and parsed.plan_valid and parsed.normalized.startswith('+60') and parsed.normalized!='+60389210800':
        return parsed.normalized
    return ''


def parse_detail(body,path,day):
    if not re.fullmatch(r'product/(?:208|209|79|211|218)/[1-9]\d{0,9}/[1-9]\d{0,9}',path):
        raise ValueError('invalid_path')
    reader=Text()
    reader.feed(body.decode('utf-8-sig'))
    a=reader.parts
    if not any('manufacturer / seller' in x.lower() for x in a):
        raise ValueError('detail_schema')
    if field(a,'Ownership').lower()!='manufacturer' or field(a,'Country of manufacturing').upper()!='MALAYSIA':
        return
    name=field(a,'Manufacturer name')
    if name in ('','-') or normalize_name(name)!=normalize_name(field(a,'Company')):
        return
    kind=product_type(field(a,'Product Name'))
    if not kind:
        return
    try:
        expiry=datetime.strptime(field(a,'Expiry Date'),'%d-%m-%Y').date().isoformat()
    except ValueError:
        expiry=''
    idx=next((n for n,v in enumerate(a) if v.lower()=='company address'),None)
    if idx is None:
        return
    office=a[idx+1:]
    address=field(office,'Address')
    if address in ('','-') or field(office,'Country').upper() not in ('','-','MALAYSIA'):
        return
    # Only the company's own labelled fields. Never use the portal header/footer.
    tel=phone(field(office,'Phone Number')) or phone(field(a,'Contact person phone'))
    mail=parse_email(field(a,"Contact person's email")).normalized or ''
    if mail.lower().endswith(('@myhijau.my','@mgtc.gov.my','@mgtc.my','@greentechmalaysia.my')):
        mail=''
    if not (tel or mail):
        return
    key=normalize_name(normalize_match_text(name))
    if not key or len(name)>220 or len(address)>480:
        return
    return dict(enterprise_id=stable_id('MY','company',key),name=name,country_code='MY',
                address=address,address_type='企业联系地址',company_type=kind,product=field(a,'Product Name')[:200],
                phone=tel,email=mail,source=ORIGIN+path,expiry=expiry,
                segments=segments(field(a,'Product Name')), certificate_status=certificate_status(expiry,day))


def discover(get,day,maximum=None,*,groups=GROUPS,reject=None,remaining=None):
    """Round-robin company groups. A product ID is accepted only from its company listing."""
    companies=[]
    for group in groups:
        data=get('company/'+group,True)
        if not isinstance(data.get('data'),list):
            raise ValueError('directory_schema')
        companies.append([(group,str(v['id'])) for v in data['data'] if re.fullmatch(r'[1-9]\d{0,9}',str(v.get('id','')))])
    result={}
    for index in range(max(map(len,companies),default=0)):
        for group_rows in companies:
            if index>=len(group_rows):
                continue
            if remaining and remaining()<2:
                return list(result.values())
            group,company=group_rows[index]
            parent=f'product/{group}/{company}'
            items=get(parent,True)['data']
            for item in items:
                key=str(item.get('id',''))
                if not re.fullmatch(r'[1-9]\d{0,9}',key) or not product_type(item.get('name') or ''):
                    continue
                path=parent+'/'+key
                if remaining and remaining()<1:
                    return list(result.values())
                raw=get(path,False)
                try:
                    row=parse_detail(raw,path,day)
                except (UnicodeError, ValueError):
                    if not reject:
                        raise
                    reject(path)
                    continue
                if row:
                    result.setdefault(row['enterprise_id'],row)
                    break
            if maximum is not None and len(result)>=maximum:
                return list(result.values())
    return list(result.values())
