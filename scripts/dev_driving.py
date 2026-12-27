"""Local car directions. No remote endpoints, drive estimates or fallback lines."""
from contextlib import closing
from functools import lru_cache
import math
from threading import RLock
import time

from dev_drive_graph import ENGINE,ready,settings
from dev_map_index import REV,market
from dev_map_layers import AREAS,PACK,open_geo
from dev_map_match import inside,km
from verdantrock_leads.api.auth import ApiError

MAX_SNAP=450
MAX_VERTICES=160000


def decode_shape(shape,*,global_route=False):
    """Decode Valhalla's lossless polyline6 into WGS84 [longitude, latitude]."""
    if not isinstance(shape,str) or not 4<=len(shape)<=2_000_000:raise ValueError('shape')
    point=[0,0];i=0;result=[]
    while i<len(shape):
        for axis in (0,1):
            code=shift=0
            while True:
                if i==len(shape) or shift>30:raise ValueError('invalid polyline')
                n=ord(shape[i])-63;i+=1
                if not 0<=n<=63:raise ValueError('invalid byte')
                code|=(n&31)<<shift
                if n<32:break
                shift+=5
            point[axis]+=~(code>>1) if code&1 else code>>1
        xy=[point[1]/1e6,point[0]/1e6]
        if not inside((-180,-85.051129,180,85.051129) if global_route else (97,-1,121,28),*xy):raise ValueError('geometry outside supported regions')
        result.append(xy)
        if len(result)>MAX_VERTICES:raise ValueError('too many vertices')
    return result


def directions(trip,start,end,*,global_route=False):
    try:
        if trip['status']!=0 or trip['units']!='kilometers' or len(trip['legs'])!=1:raise ValueError
        leg=trip['legs'][0]
        line=decode_shape(leg['shape'],global_route=global_route)
        if len(line)<2:raise ValueError
        distance=round(trip['summary']['length']*1000)
        seconds=round(trip['summary']['time'])
        traced=sum(km(a,b) for a,b in zip(line,line[1:]))*1000
        if distance<1 or seconds<0 or abs(traced-distance)>max(40,distance*.08):raise ValueError
        steps=[]
        last=0
        for m in leg['maneuvers']:
            a,b=m['begin_shape_index'],m['end_shape_index']
            if type(a)!=int or type(b)!=int or not last==a<=b<len(line):raise ValueError
            if m.get('travel_mode','drive')!='drive' or not m['instruction'].strip():raise ValueError
            steps.append(dict(instruction=m['instruction'],roads=m.get('street_names') or [],turn=m['type'],
                              metres=round(m['length']*1000),seconds=round(m['time']),from_index=a,to_index=b))
            last=b
        if last!=len(line)-1 or not steps:raise ValueError
        offsets=[round(1000*km(start,line[0])),round(1000*km(end,line[-1]))]
        if max(offsets)>MAX_SNAP:raise ApiError('route_snap_too_far',422)
        return dict(geometry=line,steps=steps,metres=distance,seconds=seconds,offsets=offsets,
                    crs='WGS84',engine='Valhalla Global' if global_route else 'Valhalla '+ENGINE,live_traffic=False)
    except (KeyError,ValueError,IndexError,TypeError,OverflowError,AttributeError):
        raise ApiError('route_result_unusable',503) from None


def endpoint(service,selection,selected=None):
    if not isinstance(selection,dict):raise ApiError('invalid_input',422)
    if set(selection)=={'point'}:
        xy=selection['point']
        if not isinstance(xy,list) or len(xy)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) for x in xy):
            raise ApiError('invalid_input',422)
        choices=[pack for pack,bounds in AREAS.items() if inside(bounds,*xy) and market(pack,*xy)]
        if len(choices)!=1:raise ApiError('outside_route_area',422)
        return choices[0],xy
    if set(selection)=={'id','site'} and all(isinstance(v,str) and 0<len(v)<=160 for v in selection.values()):
        row=(selected.get(selection['id']) if selected is not None else service.destination_row(selection['id']))
        if not row:raise ApiError('not_found',404)
        for p in row['locations']:
            if p.get('route_key')!=selection['site']:continue
            if p.get('road_level') not in ('road','address','building','verified') or p['crs']!='WGS84':
                raise ApiError('route_requires_road',422)
            return PACK[row['country'].upper()],[p['lon'],p['lat']]
        raise ApiError('revision_conflict',409)
    raise ApiError('invalid_input',422)


def graph(root,pack):
    if pack not in AREAS:return None
    path=root/f'{pack}-{REV}.sqlite3'
    if not path.is_file() or path.is_symlink():return None
    with closing(open_geo(path)) as db:
        version,digest=db.execute('SELECT rev,digest FROM metadata').fetchone()
    return ready(root,pack,digest) if version==REV else None


@lru_cache(maxsize=2)
def _actor(folder):
    import valhalla
    return valhalla.Actor(settings(folder))


class LocalDriver:
    def __init__(self):
        self.lock=RLock()

    def calculate(self,folder,start,end):
        if not folder:raise ApiError('route_graph_missing',503)
        if km(start,end)<.005:raise ApiError('route_endpoints_equal',422)
        with self.lock:
            try:
                import valhalla
                started=time.monotonic()
                engine=_actor(folder)
                loaded=time.monotonic()
            except (ImportError,OSError,ValueError,RuntimeError,AttributeError):
                raise ApiError('route_graph_unavailable',503) from None
            params={'costing':'auto','language':'zh-CN','units':'kilometers','shape_format':'polyline6',
                    'directions_type':'instructions',
                    'locations':[dict(lon=x,lat=y,type='break',search_cutoff=MAX_SNAP,radius=30,
                                      search_filter={'exclude_closures':True,'exclude_ferry':True})
                                 for x,y in (start,end)]}
            try:
                response=engine.route(params)
            except (valhalla.ValhallaError,RuntimeError,ValueError):
                raise ApiError('route_unreachable',422) from None
            route=directions(response.get('trip',{}) if isinstance(response,dict) else {},start,end)
            route.update(load_ms=round(1000*(loaded-started)),route_ms=round(1000*(time.monotonic()-loaded)))
            return route

    def plan(self,service,request):
        if set(request)!={'start','end'}:raise ApiError('invalid_input',422)
        scope,_=service.authorize()
        identities=[v['id'] for v in request.values() if isinstance(v,dict) and set(v)=={'id','site'}
                    and all(isinstance(x,str) and 0<len(x)<=160 for x in v.values())]
        selected=service.destination_rows(identities) if identities else {}
        source,start=endpoint(service,request['start'],selected)
        target,end=endpoint(service,request['end'],selected)
        if source!=target:raise ApiError('separate_route_networks',422)
        folder=graph(service.root(scope),source)
        result=self.calculate(folder,start,end)
        if service.authorize()[0]!=scope:raise ApiError('scope_forbidden',403)
        result['pack']=source
        return result
