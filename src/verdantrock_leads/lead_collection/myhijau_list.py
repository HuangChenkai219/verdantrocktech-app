"""Use company and product list projections without dispatching any detail request."""
from datetime import datetime, timedelta, timezone
import re

from ..cleaning import normalize_match_text, normalize_name
from .contracts import stable_id
from .myhijau import ORIGIN, phone
from .target_markets import certificate_status, product_type, segments


def project_company(company, products, group, received, listed, now):
    if min(received,listed)+timedelta(days=30)<=now or max(received,listed)>now:
        return
    name=' '.join((company.get('company_name') or '').split())
    key=normalize_name(normalize_match_text(name))
    code=str(company.get('id',''))
    if not key or not re.fullmatch('[1-9][0-9]{0,9}',code):
        return
    # Verified against the same company and product IDs in the labelled Manufacturer
    # details. Do not promote a seller, a different certificate holder, or an unknown role.
    matches=[r for r in products if r.get('role')==2 and str(r.get('company'))==code
             and product_type(r.get('name') or '') and re.fullmatch('[1-9][0-9]{0,9}',str(r.get('id','')))]
    if not matches:
        return
    tel=''
    for field in ('full_phone_no','phone_no'):
        value=str(company.get(field) or '')
        if re.search(r'private|personal|私人|个人',value,re.I):
            continue
        tel=next((v for part in re.split('[,;/|]',value) if (v:=phone(part.strip()))),'')
        if tel:
            break
    address=', '.join(dict.fromkeys(str(company.get(k) or '').strip(' ,') for k in
                       ('address_1','address_2','address_3','postcode','city') if
                       str(company.get(k) or '').strip(' ,-').upper() not in ('','NA','N/A','NULL')))
    if not tel or not address or not any(company.get(k) for k in ('address_1','address_2','address_3')):
        return
    best=min(matches,key=lambda r:product_type(r['name'])!='管桩')
    try:
        expiry=datetime.strptime(best.get('expiry') or '', '%d-%m-%Y').date().isoformat()
    except (ValueError,TypeError):
        expiry=''
    return dict(name=name,enterprise_id=stable_id('MY','company',key),country_code='MY',
                product=best['name'],company_type=product_type(best['name']),
                address_type='企业联系地址',address=address,phone=tel,email='',
                source=ORIGIN+'product/'+group+'/'+code,listing_product=str(best['id']),
                segments=segments(*(r['name'] for r in matches)),expiry=expiry,
                certificate_status=certificate_status(expiry,now.astimezone(timezone(timedelta(hours=8))).date()),
                _received=min(received,listed).isoformat())


def company_rows(data):
    keys=('id','company_name','address_1','address_2','address_3','full_phone_no',
          'phone_no','postcode','city','product_count','updated_at')
    return [{k:r[k] for k in keys if k in r and type(r[k]) in (str,int)} for r in data['data']]


def product_rows(data):
    result=[]
    for r in data['data']:
        app=r.get('application') or {}
        result.append(dict(company=str(app.get('company_id')),role=app.get('product_ownership') if
            type(app.get('product_ownership')) is int else None, name=r.get('name') or '',
            id=str(r.get('id')),expiry=app.get('myhijau_exp_date')))
    return result


def list_coverage(cache, groups, current, fetch, attempts, allowance, now, refresh=False,missing=None):
    """Resume within list-only scope; every page has its own receipt and original clock."""
    by_key={r['enterprise_id']:r for r in current}
    stats=dict(listed=0,qualified=0,missing_contact=0,unrelated=0,pending_lists=0)
    def load(key,path,project):
        seen=cache.load(key,listing=False)
        if seen and not refresh and datetime.fromisoformat(seen['received'])+timedelta(days=27)>now:
            return seen
        if len(attempts)>=allowance:
            return seen
        items=[]
        page=1
        while True:
            if len(attempts)>=allowance:
                return seen
            data=fetch(path,True,page)
            items.extend(project(data))
            total=int(data.get('total_pages') or 1)
            if page==total:
                break
            if page>total or not data['data']:
                raise ValueError('pagination_drift')
            page+=1
        if len(items)!=int(data.get('total',len(items))):
            raise ValueError('pagination_drift')
        value=dict(rows=items,received=cache.directory.worker.clock().isoformat(),usage=attempts[-1])
        cache.save(key,value)
        return value

    # Previously retained product names can prioritise missing families. They are
    # not used as proof when a fresh list is required.
    for group in groups:
        if missing is not None and not any(path.startswith('product/'+group+'/') for path in missing):
            continue
        key='listing:company/'+group
        companies=cache.load(key,listing=False)
        if not companies and not refresh and cache.load('company/'+group+':1',listing=True):
            continue
        companies=load(key,'company/'+group,company_rows)
        if not companies:
            stats['pending_lists']+=1
            continue
        for company in companies['rows']:
            cid=str(company['id'])
            path='product/'+group+'/'+cid
            if missing is not None and path not in missing:
                continue
            detail=cache.load('roles:'+path,listing=False)
            if not detail and not refresh and missing is None:
                page=cache.load(path+':1',listing=True)
                if page and (not any(product_type(v['name']) for v in page['data']) and page['pages']==1):
                    continue
                company_key=stable_id('MY','company',normalize_name(normalize_match_text(company['company_name'])))
                if company_key in by_key:
                    continue
            detail=load('roles:'+path,path,product_rows)
            if not detail:
                stats['pending_lists']+=1
                continue
            stats['listed']+=1
            if missing is not None:
                missing.discard(path)
            value=project_company(company,detail['rows'],group,datetime.fromisoformat(companies['received']),
                                  datetime.fromisoformat(detail['received']),cache.directory.worker.clock())
            if not value:
                if any(v.get('company')==cid and v.get('role')==2 and product_type(v['name']) for v in detail['rows']):
                    stats['missing_contact']+=1
                else:
                    stats['unrelated']+=1
                continue
            stats['qualified']+=1
            prior=by_key.get(value['enterprise_id'])
            if not prior or prior.get('listing_product') and value['_received']>prior.get('_received',''):
                by_key[value['enterprise_id']]=value
    return list(by_key.values()),stats
