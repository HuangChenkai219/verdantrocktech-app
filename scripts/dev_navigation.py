"""Build a single-use handoff from an authorized formal record. No provider HTTP client."""
import math
import re
from urllib.parse import urlencode, quote
from uuid import UUID

from fastapi import Depends, Request, Query, Body
from dev_map_match import EXTENTS,inside
import dev_navigation_review as approval
from verdantrock_leads.api.auth import ApiError
from verdantrock_leads.lead_collection.contracts import fingerprint
from verdantrock_leads.multi_source.config import Limits
from verdantrock_leads.multi_source.types import ProviderError
from verdantrock_leads.multi_source.usage import UsageLedger
from verdantrock_leads.worker.contracts import WorkerError

MARKET={'cn':'中国大陆','sg':'Singapore','my':'Malaysia','vn':'Vietnam'}


def usable(cc,point):
    if point.get('crs')!='WGS84' or not point.get('source'):return False
    x,y=point.get('lon'),point.get('lat')
    if any(type(v) not in (float,int) or not math.isfinite(v) for v in (x,y)):return False
    if not inside(EXTENTS[cc.upper()],x,y):return False
    if point.get('road_level') in ('road','building') and point['precision'] in ('street','place','company_place'):
        return True
    if point['precision']=='address':return True
    return point['precision']=='manual' and point.get('verified') is True


def clean(value):
    # Keep only one explicitly selected public field, never contact fields, evidence or IDs.
    text=' '.join(str(value or '').split())
    if not text or re.search(r'\S+@\S+\.\S+|https?://|(?:电话|手机|联系人|电邮|fax|tel)[：:\s]+|'
                             r'(?<!\d)\+?\d{8,15}(?!\d)|\+\d{1,3}[\s-]+\d{2,4}[\s-]+\d{3,}',text,re.I):
        raise ValueError('destination')
    return text


def destinations(row):
    cc=row['country']
    if cc not in MARKET:raise ValueError('market')
    sites={}
    for address in [row['address'],*row.get('sites',[])]:
        if address:sites.setdefault(address,None)
    for point in row['locations']:
        if point.get('address'):sites[point['address']]=point
    answer=[]
    for address,point in sites.items():
        options=['company','address']
        trusted=bool(point and usable(cc,point))
        site=dict(address=address,site=fingerprint([row['id'],address,point]),
                  nearby=bool(trusted and point.get('road_level') in ('road','building')),
                  purpose=point.get('purpose') if point else None,
                  address_label=row['addressLabel'] if address==row['address'] else '名录站点',
                  precision=point['precision'] if point else 'missing',
                  verified=bool(trusted and point.get('verified')),choices=options)
        if trusted:
            site['lon']=round(point['lon'],6)
            site['lat']=round(point['lat'],6)
            # Coordinate search can resolve to another tenant of this building.
            if cc=='cn' or site['verified']:options.append('point')
            if cc!='cn':options.append('route')
        answer.append(site)
    return answer


def build_link(row,site,action,mobile):
    if action not in site['choices'] or type(mobile) is not bool:raise ValueError('intent')
    cc=row['country']
    if cc=='cn':
        if action=='point':
            # AMap documents WGS84 on /marker. /navigation assumes native map
            # coordinates. Never silently put WGS84 numbers into that endpoint.
            url='https://uri.amap.com/marker'
            args=dict(position=f"{site['lon']:.6f},{site['lat']:.6f}",coordinate='wgs84')
        elif action in ('company','address'):
            url='https://uri.amap.com/search'
            args=dict(keyword=clean(row['name'] if action=='company' else site['address']))
            if row.get('city'):args['city']=clean(row['city'])
        else:raise ValueError('intent')
        args.update(src='VerdantRock',callnative='1' if mobile else '0')
    else:
        url='https://www.google.com/maps/search/'
        args=dict(api='1')
        if action in ('company','address'):
            value=clean(row['name'] if action=='company' else site['address'])
            town=[clean(row['city'])] if cc!='sg' and row.get('city') else []
            args['query']=', '.join(dict.fromkeys([value,*town,MARKET[cc]]))
        else:
            coords=f"{site['lat']:.6f},{site['lon']:.6f}"
            if action=='point':args['query']=coords
            elif action=='route':
                url='https://www.google.com/maps/dir/'
                target=coords if site['verified'] or site['nearby'] else clean(site['address'])+', '+MARKET[cc]
                if '@' in target or '://' in target:raise ValueError('route')
                args.update(destination=target,travelmode='driving')
                # Turn-by-turn is opt-in for a manually checked gate only. A
                # house number, a registered office or a POI is not a gate.
                if mobile and site['verified'] and site['purpose']=='entrance':
                    args['dir_action']='navigate'
            else:raise ValueError('intent')
    link=url+'?'+urlencode(args,quote_via=quote)
    if len(link)>2048:raise ValueError('map_link_length')
    return link


def baidu_link(row,site,action):
    """QR only. Web direction requires a named origin, so show the confirmed marker first."""
    if row['country']!='cn' or action not in site['choices']:raise ValueError('baidu destination')
    args=dict(output='html',src='webapp.VerdantRock.Visits')
    if action=='point':
        page='marker'
        args.update(location=f"{site['lat']:.6f},{site['lon']:.6f}",coord_type='wgs84',
                    title='拜访目的地',content='请核对实际入口')
    elif action in ('company','address'):
        page='place/search'
        args.update(query=clean(row['name'] if action=='company' else site['address']),
                    region=clean(row.get('city') or '广东省'))
    else:raise ValueError('baidu intent')
    url='https://api.map.baidu.com/'+page+'?'+urlencode(args,quote_via=quote)
    if len(url)>2048:raise ValueError('map_link_length')
    return url


def prepare(row,scope,baidu=None):
    provider='amap' if row['country']=='cn' else 'google'
    if row['country']!='cn':baidu=None
    if baidu and (not scope or 'amap' not in scope['platforms']):provider='baidu'
    result=dict(provider=provider,available=False,can_review=scope is None)
    if not baidu and (not scope or provider not in scope['platforms']):return result
    sites=destinations(row)
    for site in sites:
        for option in list(site['choices']):
            try:build_link(row,site,option,True)
            except ValueError:site['choices'].remove(option)
    primary=baidu if provider=='baidu' else scope
    result.update(available=True,sites=sites,name=row['name'],country=row['country'],
                  city=row.get('city',''),profile=primary.get('profile','baidu'),valid_until=primary.get('valid_until'))
    if baidu:
        result['baidu']=True
        result['valid_until']=min(result['valid_until'],baidu['valid_until'])
    result['token']=fingerprint([primary['revision'],baidu and baidu['revision'],row['id'],row['address_key'],row['revision'],result])
    return result


def _read(service,identity):
    if not isinstance(identity,str) or not 1<=len(identity)<=160:raise ValueError('identity')
    _,actor=service.authorize()
    # Snapshot enforces current source grants and admission. No arbitrary
    # address/URL/coordinate can be passed by the webview.
    row=service.destination_row(identity)
    if row is None:raise ApiError('not_found',404)
    try:
        scope=approval.current(service.owner,service.worker)
    except WorkerError as e:
        if e.code not in ('authorization_missing','authorization_expired'):raise
        scope=None
    if scope and scope['binding']['owner']!=actor.employee_id:raise ApiError('scope_forbidden',403)
    baidu=None
    if row['country']=='cn':
        try:
            grant=approval.baidu_current(service.owner,service.worker)
            if grant['binding']['owner']==actor.employee_id:baidu=grant
        except WorkerError:
            # An absent, expired or invalid Baidu grant never affects the existing AMap grant.
            pass
    return row,scope,baidu,prepare(row,scope,baidu)


def authorize_delivery(service,operation,body):
    if (set(body)!={'id','token','site','action','delivery','confirmed'} or body['confirmed'] is not True
            or body['delivery'] not in ('open','qr') or str(UUID(operation))!=operation):
        raise ValueError('handoff')
    row,scope,baidu,opts=_read(service,body['id'])
    if not opts['available']:raise ApiError('scope_forbidden',403)
    if opts['token']!=body['token']:raise ApiError('revision_conflict',409)
    site=next((item for item in opts['sites'] if item['site']==body['site']),None)
    if not site:raise ApiError('revision_conflict',409)
    qr=body['delivery']=='qr'
    if opts['provider']=='baidu':
        if not qr:raise ApiError('scope_forbidden',403)
        url=baidu_link(row,site,body['action'])
    else:
        url=build_link(row,site,body['action'],qr)
        if approval.current(service.owner,service.worker)!=scope:raise ApiError('revision_conflict',409)
    result=dict(operation_id=operation,provider=opts['provider'],delivery=body['delivery'],url=url)
    if qr and baidu:
        if approval.baidu_current(service.owner,service.worker)!=baidu:raise ApiError('revision_conflict',409)
        if opts['provider']=='amap':result['baidu_url']=baidu_link(row,site,body['action'])
    if not qr:
        reserve_handoff(service,scope,operation,row['id'],opts['provider'],body['action'])
    return result


def reserve_handoff(service,scope,operation,identity,provider,action):
    # This ledger entry accounts for issuing one user-requested browser link.
    # It is not a geocoding result or confirmation that the browser reached it.
    label=approval.PROVIDER+'_'+scope['profile']
    identity_key=fingerprint([scope['revision'],identity])
    def guard(db,source,run_id,intent,cost):
        if db.execute('SELECT 1 FROM provider_usage WHERE provider=? AND run_id=?',(source,run_id)).fetchone():
            raise ApiError('operation_conflict',409)
        if scope['profile']=='trial':
            sent=[r[0] for r in db.execute('SELECT sku FROM provider_usage WHERE provider=?',(source,))]
            if len(sent)>=scope['trial_launches'] or len(set(sent)|{identity_key})>scope['trial_companies']:
                raise ApiError('scope_forbidden',403)
    ledger=UsageLedger(service.worker.path,initialize=False,reservation_guard=guard)
    try:
        ticket=ledger.reserve(label,operation,'manual_link_'+provider+'_'+action,identity_key,0,
                              Limits(max_requests_per_day=1000,max_requests_per_run=1,
                                     min_interval_seconds=0,monthly_budget_usd=0))
        ledger.finish(ticket,'ok')
    except ProviderError as exc:
        raise ApiError(exc.code,429) from None


def install(app,service,require,safe):
    @app.post('/v1/enterprise-map/navigation/review')
    def navigation_review(request:Request,body:dict=Body(...),principal=Depends(require('read'))):
        def review():
            if set(body)!={'profile'} or body['profile'] not in ('manual','trial','google','baidu'):
                raise ValueError('profile')
            _,actor=service.authorize()
            if actor.employee_id!=principal.employee_id:raise ApiError('scope_forbidden',403)
            # Only the verified Windows owner can accept the native dialog. An
            # HTTP request cannot itself grant data egress or replace a grant.
            if body['profile']=='baidu':
                return dict(accepted=approval.issue_baidu()['provider']=='baidu')
            grant=approval.issue(body['profile'])
            return dict(accepted=grant['profile']==body['profile'])
        return safe(review)

    @app.get('/v1/enterprise-map/navigation')
    def navigation_options(id:str=Query(min_length=1,max_length=160),principal=Depends(require('read'))):
        return safe(lambda:_read(service,id)[3])

    @app.post('/v1/enterprise-map/navigation')
    def navigation_delivery(request:Request,body:dict=Body(...),principal=Depends(require('read'))):
        return safe(lambda:authorize_delivery(service,request.headers.get('idempotency-key',''),body))
