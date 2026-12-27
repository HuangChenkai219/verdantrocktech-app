"""Online-first public tiles with the local map still usable on a slow connection."""
from collections import OrderedDict
from concurrent.futures import Future
from threading import RLock,Lock
from uuid import uuid4
import base64
import sqlite3
import time

from dev_global_basemap import metadata,tile_url
from dev_map_transport import MapTransport
import dev_map_online_review as policy
from dev_myhijau import Directory
from verdantrock_leads.api.auth import ApiError
from verdantrock_leads.multi_source.types import ProviderError
from verdantrock_leads.worker.contracts import WorkerError
import d4_workspaces as ws

FAILURES=(WorkerError,ProviderError,ws.WorkspaceError,sqlite3.Error,OSError,ValueError,KeyError)


class TileCache:
    """Coalesce concurrent reads and bound both the byte count and the lifetime."""
    def __init__(self,max_bytes=48*1024*1024):
        self.limit=max_bytes
        self.lock=Lock()
        self.values=OrderedDict()
        self.pending={}
        self.size=0
        self.epoch=0

    def clear(self):
        with self.lock:
            self.values.clear()
            self.size=0
            self.epoch+=1

    def get(self,key,load):
        with self.lock:
            old=self.values.pop(key,None)
            if old:
                if time.monotonic()<old[0]:
                    self.values[key]=old
                    return old[1]
                self.size-=len(old[1])
            epoch=self.epoch
            waiting=self.pending.get((epoch,key))
            if not waiting:
                future=Future()
                self.pending[epoch,key]=future
        if waiting:return waiting.result(timeout=24)
        try:
            data=load()
            with self.lock:
                if epoch==self.epoch and len(data)<=self.limit:
                    self.values[key]=(time.monotonic()+1800,data)
                    self.size+=len(data)
                    while self.size>self.limit or len(self.values)>192:
                        self.size-=len(self.values.popitem(last=False)[1][1])
            future.set_result(data)
            return data
        except Exception as error:
            future.set_exception(error)
            raise
        finally:
            with self.lock:self.pending.pop((epoch,key),None)


class MapDirectory(Directory):
    policy_reader=staticmethod(policy.current)
    source='openfreemap'


class OnlineMap:
    def __init__(self,service):
        from dev_public_places import PublicPlaces
        self.directory=MapDirectory(service.owner,service.connection,service.verify)
        self.transport=MapTransport(self.directory)
        self.cache=TileCache()
        self.lock=RLock()
        self.session=None
        self.public=PublicPlaces(self.directory,self.transport)

    def available(self):
        try:
            scope,_=self.directory.authorize()
            with self.directory.worker.store.connect() as db:
                self.directory.worker._emergency_gate(db,'openfreemap')
            return dict(default_online=True,public=scope['public'])
        except (*FAILURES,ApiError):
            self.cache.clear()
            return None

    def _current(self,scope,view):
        return self.session==(view,scope['revision'])

    def _template(self,scope,valid):
        # Use the official TileJSON, not an old trial snapshot. A cache miss
        # is single-flight, and never runs without a visible map request.
        def get():
            return self.transport.fetch(scope,str(uuid4()),'openfreemap','metadata',policy.META,
                lambda raw:metadata(raw).encode(),valid=valid)
        return self.cache.get(('metadata',scope['revision']),get).decode()

    def submit(self,key,body):
        action=body.get('action')
        if action=='global_close' and set(body)=={'action','view'}:
            with self.lock:
                if self.session and self.session[0]==body['view']:self.session=None
            return dict(status='closed',operation_id=key)
        try:
            scope,_=self.directory.authorize()
            if action=='global_open' and set(body)=={'action','confirmed'} and body['confirmed'] is True:
                with self.directory.worker.store.connect() as db:
                    self.directory.worker._emergency_gate(db,'openfreemap')
                view=str(uuid4())
                with self.lock:self.session=(view,scope['revision'])
                return dict(status='ready',operation_id=key,view=view,default_online=True)
            if action in ('public_search','public_route'):
                return self.public.submit(scope,key,body)
            if action!='global_tile' or set(body)!={'action','view','z','x','y'}:raise ApiError('invalid_input',422)
            valid=lambda:self._current(scope,body['view'])
            if not valid():raise ApiError('view_closed',403)
            z,x,y=(body[k] for k in ('z','x','y'))
            if any(type(v) is not int for v in (x,y,z)) or not 1<=z<=14 or not (0<=x<2**z and 0<=y<2**z):
                raise ApiError('invalid_input',422)
            template=self._template(scope,valid)
            url=tile_url(template,z,x,y)
            def load():
                try:
                    return self.transport.fetch(scope,key,'openfreemap','view',url,lambda packet:packet,valid=valid)
                except WorkerError as exc:
                    if exc.code=='map_version':self.cache.clear()
                    raise
            raw=self.cache.get((scope['revision'],url),load)
            if not valid():raise ApiError('view_closed',403)
            return dict(operation_id=key,packet=base64.b64encode(raw).decode('ascii'))
        except FAILURES as exc:
            code=getattr(exc,'code','')
            if code=='daily_quota':raise ApiError('map_public_quota',429) from None
            if code in ('authorization_scope','authorization_revoked','authorization_missing','emergency_stopped'):
                self.cache.clear()
                raise ApiError('map_online_denied',403) from None
            raise ApiError('map_online_unavailable',503) from None
