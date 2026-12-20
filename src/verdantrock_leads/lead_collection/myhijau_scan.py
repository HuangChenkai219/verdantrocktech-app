"""Bounded, resumable MyHIJAU directory enumeration. No raw listing or contacts in logs."""
from collections import Counter
from datetime import datetime
import re

from .contracts import fingerprint
from .myhijau import ORIGIN, parse_detail, product_type, certificate_status, segments


class BudgetReached(Exception):
    pass


def project(data, companies):
    rows=[]
    for obj in data['data']:
        key=str(obj.get('id',''))
        if not re.fullmatch(r'[1-9]\d{0,9}',key):
            raise ValueError('invalid_directory_id')
        if companies:
            # Do not retain contact persons or unrelated fields in list projections.
            fields=('company_name','updated_at','address_1','address_2','address_3','phone_no','full_phone_no','product_count')
            rows.append(dict(id=key,version=fingerprint([obj.get(k) for k in fields])))
        else:
            name=str(obj.get('name') or '')[:400]
            app=obj.get('application') or {}
            end=app.get('myhijau_exp_date')
            rows.append(dict(id=key,name=name,expiry=end,version=fingerprint(
                [name,end,obj.get('updated_at'),app.get('updated_at'),obj.get('status')])))
    return dict(data=rows,total=int(data.get('total',len(rows))),
                pages=int(data.get('total_pages',1) or 1))


def scan(get,day,groups,existing,cache,remaining,reject,*,retained_only=False,missing_parents=None):
    """Enumerate every listing. One verified detail suffices per manufacturer."""
    old={r['source'][len(ORIGIN):]:r for r in existing if r['source'].startswith(ORIGIN)}
    result={}
    entries=[]
    product_ids=set()
    visited=0
    skipped=[]
    known=set()
    by_group={}
    hits=0

    def request(path,listing,page=1):
        if retained_only or remaining()<=0:
            raise BudgetReached
        return get(path,listing) if page==1 else get(path,listing,page)

    def pages(path):
        nonlocal hits
        rows={}
        page=1
        total=None
        while True:
            token=f'{path}:{page}'
            block=cache.load(token,listing=True)
            if block is None:
                block=project(request(path,True,page),path.startswith('company/'))
                cache.save(token,block)
            else:
                hits+=1
            if total is None:
                total=block['total']
            if total!=block['total'] or page>block['pages'] or (not block['data'] and total):
                raise ValueError('pagination_drift')
            previous=len(rows)
            for item in block['data']:
                rows[item['id']]=item
            if page==block['pages']:
                if len(rows)!=total:
                    raise ValueError('pagination_drift')
                return list(rows.values())
            if len(rows)==previous or len(rows)>=total:
                raise ValueError('pagination_drift')
            page+=1

    def resolve(parent,company,items,*,defer=False):
        nonlocal hits
        candidates=[]
        for item in items:
            category=product_type(item['name'])
            if not category:
                continue
            path=parent+'/'+item['id']
            candidates.append((path,item,category))
        # Prefer explicit spun pile evidence over generic precast product families.
        candidates.sort(key=lambda x:(x[2]!='管桩',x[0] not in old))
        fetched=False
        missing=False
        for path,item,_ in candidates:
            version=fingerprint([company['version'],item['version']])
            saved=cache.load(path,listing=False)
            if saved and saved['version']==version:
                hits+=1
                row=saved['row']
            elif not saved and path in old and not cache.refresh:
                # Reuse pre-upgrade evidence in place, without extending retention.
                row=old[path]
                hits+=1
                if not retained_only:
                    cache.save(path,dict(version=version,row=None,reference=True))
            else:
                if retained_only:
                    missing=True
                    continue
                if defer and fetched:
                    return deferred
                raw=request(path,False)
                fetched=True
                try:
                    row=parse_detail(raw,path,day)
                except (ValueError,UnicodeError):
                    reject(path)
                    skipped.append(path)
                    continue
                cache.save(path,dict(version=version,row=row))
            if saved and saved.get('reference') and saved['version']==version:
                row=old.get(path)
                if not row:
                    if retained_only:
                        missing=True
                        continue
                    row=parse_detail(request(path,False),path,day)
                    cache.save(path,dict(version=version,row=row))
            if row and product_type(row['product']):
                return dict(row, company_type=product_type(row['product']),
                            segments=segments(row['product']), certificate_status=certificate_status(row['expiry'],day))
        return unavailable if missing else None

    deferred=object()
    unavailable=object()
    interrupted=False
    try:
        for group in groups:
            companies=pages('company/'+group)
            by_group[group]=dict(entries=len(companies),visited=0,products=0,targets=0)
            entries.extend((group,c) for c in companies)
        # Give each company an opportunity before using the day's remaining
        # budget on further product variants. Continue with all deferred items.
        queue=[(group,company,None) for group,company in entries]
        for group,company,revisit in queue:
            parent='product/'+group+'/'+company['id']
            items=pages(parent) if revisit is None else revisit
            if revisit is None:
                by_group[group]['products']+=len(items)
            product_ids.update(item['id'] for item in items)
            known.add(company['id'])
            before=len(skipped)
            row=resolve(parent,company,items,defer=revisit is None)
            if row is unavailable:
                if missing_parents is not None:
                    missing_parents.add(parent)
                continue
            if row is deferred:
                if before==len(skipped):
                    queue.append((group,company,items))
                continue
            if row:
                by_group[group]['targets']+=1
                prior=result.get(row['enterprise_id'])
                if not prior or (row['company_type']=='管桩' and prior['company_type']!='管桩') or (
                        prior['company_type']==row['company_type'] and
                        int(bool(row['phone']))+int(bool(row['email']))>int(bool(prior['phone']))+int(bool(prior['email']))):
                    result[row['enterprise_id']]=row
            if row or before==len(skipped):
                visited+=1
                by_group[group]['visited']+=1
    except BudgetReached:
        interrupted=True
    partial=interrupted or visited!=len(entries) or len(by_group)!=len(groups)
    counts=Counter(r['company_type'] for r in result.values())
    return list(result.values()),dict(entries=len(entries),visited=visited,products=len(product_ids),
        companies=len(known),targets=len(result),categories=dict(counts),by_group=by_group,
        remaining=len(entries)-visited if len(by_group)==len(groups) else None,partial=partial,
        rejected=len(skipped),cache_hits=hits)
