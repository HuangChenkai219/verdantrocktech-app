"""Opt-in public place and passenger-car requests; no access to the business stores."""
from collections import OrderedDict
from threading import Lock
from urllib.parse import urlencode
from uuid import uuid4
import json
import math
import re

import dev_map_online_review as policy
from dev_driving import directions
from verdantrock_leads.api.auth import ApiError

SEARCH='photon_interactive'
ROUTE='valhalla_interactive'


def query_url(query):
    if (not isinstance(query,str) or not 2<=len(query.strip())<=120 or not query.isprintable()
            or re.search(r'@|://|[0-9][0-9 -]{7,}[0-9]|[+-]?\d{1,3}\.\d{3,}\s*[,， ]\s*[+-]?\d{1,3}\.\d{3,}',query)):
        raise ApiError('invalid_public_query',422)
    return policy.SEARCH+'?'+urlencode(dict(q=query.strip(),limit=8))


def route_url(a,b):
    if a==b:raise ApiError('route_endpoints_equal',422)
    payload=dict(locations=[dict(lon=x,lat=y) for x,y in (a,b)],costing='auto',
                 units='kilometers',language='zh-CN',shape_format='polyline6')
    return policy.ROUTE+'?'+urlencode({'json':json.dumps(payload,separators=(',',':'))})


def places(body):
    doc=json.loads(body)
    if doc.get('type')!='FeatureCollection' or not isinstance(doc.get('features'),list):raise ValueError('places')
    output=[];seen=set()
    def text(v):return v.strip()[:120] if isinstance(v,str) and v.isprintable() else ''
    for row in doc['features'][:16]:
        geo=row.get('geometry') or {}
        if geo.get('type')!='Point':continue
        xy=geo.get('coordinates')
        if (not isinstance(xy,list) or len(xy)!=2 or any(type(v) not in (float,int) or not math.isfinite(v) for v in xy)
                or abs(xy[0])>180 or abs(xy[1])>85):continue
        p=row.get('properties') or {}
        name=text(p.get('name'))
        kind=text(p.get('type'))
        # Photon may classify a named attraction as an address-level "house".
        # Only accept it with an explicit public OSM tag, never a residence.
        osm=(text(p.get('osm_key')),text(p.get('osm_value')))
        if kind=='house' and not (
                osm[0] in {'historic','tourism','public_transport','railway','aeroway','leisure'}
                or osm[0]=='amenity' and osm[1] in {'university','hospital','library','townhall','bus_station','ferry_terminal','theatre','school','place_of_worship'}
                or osm[0]=='building' and osm[1] in {'train_station','transportation','public','civic','stadium','cathedral','university','museum'}):
            continue
        if not name or kind in ('country','state','county','postcode','city','district','locality'):continue
        ident=(name,*xy)
        if ident in seen:continue
        seen.add(ident)
        detail=' · '.join(dict.fromkeys(t for k in ('country','state','city','district','street')
                                      if (t:=text(p.get(k))) and t!=name))
        output.append(dict(name=name,detail=detail or '公开地点 · 请核对入口',xy=xy))
        if len(output)==8:break
    return output


def public_route(body,a,b):
    data=json.loads(body)
    return directions(data['trip'],a,b,global_route=True)


class PublicPlaces:
    def __init__(self,directory,transport):
        self.directory,self.transport=directory,transport
        self.lock=Lock()
        self.ids=OrderedDict()

    def submit(self,scope,key,body):
        if not scope['public'] or body.get('confirmed') is not True:raise ApiError('scope_forbidden',403)
        if body.get('action')=='public_search' and set(body)=={'action','confirmed','query'}:
            url=query_url(body['query'])
            hits=self.transport.fetch(scope,key,SEARCH,'search',url,places)
            with self.lock:
                for hit in hits:
                    token=str(uuid4())
                    hit['public_id']=token
                    # Never keep a search history or client-supplied coordinates.
                    self.ids[token]=scope['revision'],tuple(hit['xy'])
                while len(self.ids)>128:self.ids.popitem(last=False)
            return dict(operation_id=key,items=hits)
        if body.get('action')=='public_route' and set(body)=={'action','confirmed','start','end'}:
            pair=[]
            with self.lock:
                for field in ('start','end'):
                    name=body[field]
                    known=self.ids.get(name) if isinstance(name,str) else None
                    if not known or known[0]!=scope['revision']:raise ApiError('public_point_missing',409)
                    pair.append(known[1])
            a,b=pair
            route=self.transport.fetch(scope,key,ROUTE,'route',route_url(a,b),lambda raw:public_route(raw,a,b))
            return dict(operation_id=key,journey=route)
        raise ApiError('invalid_input',422)
