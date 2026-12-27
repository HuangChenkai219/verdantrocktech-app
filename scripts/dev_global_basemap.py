"""Attended, bounded OpenFreeMap display trial. Never accepts an external URL."""
from pathlib import Path
from uuid import uuid4
from threading import RLock
import base64
import json
import math
import re
import subprocess
import time
import zlib
import requests

import d4_workspaces as ws
import dev_global_basemap_review as review
from dev_myhijau import Directory
from verdantrock_leads.api.auth import ApiError
from verdantrock_leads.multi_source.config import Limits
from verdantrock_leads.multi_source.types import ProviderError
from verdantrock_leads.multi_source.usage import UsageLedger
from verdantrock_leads.response_diagnostics import ResponseFingerprint,ResponseRejection
from verdantrock_leads.worker.contracts import WorkerError

TEMPLATE=re.compile(r'https://tiles\.openfreemap\.org/planet/(?:[a-zA-Z0-9_-]{1,64}/)?\{z\}/\{x\}/\{y\}\.pbf')
CHECKED='openfreemap_verified_view_v1'
# Four public city-centre reference views. Never substitute customer or user points.
SAMPLES={'CN':(116.397,39.906),'SG':(103.854,1.286),'MY':(101.711,3.157),'VN':(105.852,21.027)}


def cell(lon,lat,z=13):
    n=2**z
    return z,int((lon+180)*n/360),int((1-math.asinh(math.tan(math.radians(lat)))/math.pi)*n/2)


def tile_url(template,z,x,y):
    if (not TEMPLATE.fullmatch(template) or any(type(v) is not int for v in (x,y,z))
            or not 1<=z<=14 or not (0<=x<2**z and 0<=y<2**z)):
        raise ValueError('tile range')
    return template.format(z=z,x=x,y=y)


def inflate(raw,cap):
    if raw.startswith(b'\x1f\x8b'):
        unpack=zlib.decompressobj(31)
        raw=unpack.decompress(raw,cap+1)
        if not unpack.eof or unpack.unused_data:raise ValueError('gzip')
    if len(raw)>cap:raise ValueError('size')
    return raw


def style(raw):
    obj=json.loads(raw)
    if obj.get('version')!=8 or not any(s.get('type')=='vector' and s.get('url')==review.TILEJSON
            for s in obj['sources'].values()):raise ValueError('unexpected_style')
    return True


def metadata(raw):
    info=json.loads(raw)
    tile=info['tiles'][0]
    if not TEMPLATE.fullmatch(tile) or info['maxzoom']<14:raise ValueError('unexpected_tiles')
    return tile


def validate(raw):
    proc=subprocess.run(['node',str(Path(__file__).resolve().parents[1]/'desktop/scripts/check-map-tile.mjs')],
        input=raw,capture_output=True,timeout=20,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if proc.returncode:raise ValueError('tile_parser')
    return json.loads(proc.stdout)


class Online(Directory):
    source=review.SOURCE
    policy_reader=staticmethod(review.current)

    def check(self,scope):
        if self.authorize()[0]!=scope:raise WorkerError('authorization_scope')
        with self.worker.store.connect() as db:self.worker._emergency_gate(db,self.source)

    def usage(self,scope):
        with self.worker.store.connect() as db:
            return db.execute('SELECT COUNT(*) FROM provider_usage WHERE provider=? AND substr(created_at,1,10)=?',
                              (self.source,self.worker.clock().date().isoformat())).fetchone()[0]

    def read_remote(self,scope,actor,kind,parse,*,template='',coords=None,request_key=None):
        if kind=='style':url=review.STYLE
        elif kind=='metadata':url=review.TILEJSON
        elif kind in ('check','view'):url=tile_url(template,*coords)
        else:raise ValueError('channel')
        initial=kind!='view'
        self.check(scope)
        cap=scope['bytes']
        limits=Limits(max_requests_per_day=scope['daily'],max_requests_per_run=scope['validation'] if initial else 1,
                      min_interval_seconds=scope['interval'],monthly_budget_usd=0)
        def guard(db,provider,run,op,cost):
            self.worker._emergency_gate(db,self.source)
            if provider!=self.source or cost!=0 or db.execute(
                    "SELECT 1 FROM provider_usage WHERE provider=? AND status IN ('reserved','UNKNOWN')",
                    (provider,)).fetchone():raise WorkerError('unsafe_resume')
        ledger=UsageLedger(self.worker.path,initialize=False,reservation_guard=guard)
        run=scope['revision'] if initial else request_key
        if not run:raise ValueError('operation')
        ticket=ledger.reserve(self.source,run,kind,'free_view',0,limits)
        time.sleep(ledger.wait_seconds(ticket))
        try:self.check(scope)
        except Exception:
            ledger.finish(ticket,'network_error')
            raise
        data=bytearray();status=None;state='complete';ctype=''
        try:
            with requests.Session() as session:
                session.trust_env=False
                session.headers.update({'User-Agent':'VerdantRock-Desktop/1.0 (OpenFreeMap interactive viewer)',
                                        'Accept-Encoding':'identity'})
                with session.get(url,stream=True,allow_redirects=False,timeout=(6,12)) as response:
                    status=response.status_code
                    ctype=response.headers.get('Content-Type','')
                    if int(response.headers.get('Content-Length') or 0)>cap:state='too_large'
                    else:
                        for chunk in response.raw.stream(65536,decode_content=False):
                            data.extend(chunk)
                            if len(data)>cap:
                                state='too_large';break
        except (requests.exceptions.SSLError,requests.ConnectTimeout):
            ledger.finish(ticket,'network_error')
            raise WorkerError('network_unavailable') from None
        except Exception:
            if status is None:raise WorkerError('unsafe_resume') from None
            state='incomplete'
        fp=ResponseFingerprint.from_body(execution_id=run,usage_id=ticket,format='pbf' if coords else 'json',
            parser_version='ofm.v1',http_status=status,content_type=ctype,body=bytes(data),body_state=state)
        self.audit(scope,actor,str(uuid4()),self.source+'_receive',
            dict(fp.model_dump(mode='json'),channel=kind,grant=scope['revision']))
        if status!=200 or state!='complete':
            ledger.finish(ticket,'http_error' if status!=200 else 'response_limit' if state=='too_large' else 'network_error')
            raise WorkerError('map_response_unavailable')
        try:
            result=parse(inflate(bytes(data),cap))
        except Exception:
            self.audit(scope,actor,str(uuid4()),self.source+'_reject',dict(usage=ticket,
                rejection=ResponseRejection(stage='content',code='response_format').model_dump(mode='json')))
            ledger.finish(ticket,'format_error')
            raise WorkerError('map_format') from None
        ledger.finish(ticket,'ok')
        self.check(scope)
        return result

    def confirmed(self,scope,actor):
        with self.management.connect() as db:
            row=db.execute("SELECT value FROM objects WHERE kind=? AND owner=? AND json_extract(value,'$.grant')=?",
                (CHECKED,actor.employee_id,scope['revision'])).fetchone()
        if not row:return None
        doc=json.loads(row[0])
        if not TEMPLATE.fullmatch(doc['tiles']) or set(doc['samples'])!=set(SAMPLES):return None
        with self.worker.store.connect() as db:
            if db.execute("SELECT count(*) FROM provider_usage WHERE provider=? AND run_id=? AND status='ok'",
                       (self.source,scope['revision'])).fetchone()[0]!=scope['validation']:return None
        return doc['tiles']

    def preflight(self):
        scope,actor=self.authorize()
        with ws.file_lock(self.owner.directory/'ofm-view.lock'):
            with self.worker.store.connect() as db:
                if db.execute('SELECT 1 FROM provider_usage WHERE provider=? AND run_id=?',
                        (self.source,scope['revision'])).fetchone():raise WorkerError('unsafe_resume')
            self.read_remote(scope,actor,'style',style)
            print('Style source verified',flush=True)
            template=self.read_remote(scope,actor,'metadata',metadata)
            print('Tile endpoint verified',flush=True)
            samples={}
            for cc,point in SAMPLES.items():
                samples[cc]=self.read_remote(scope,actor,'check',validate,template=template,coords=cell(*point))
                print(cc,samples[cc],flush=True)
            self.audit(scope,actor,str(uuid4()),CHECKED,dict(tiles=template,samples=samples,grant=scope['revision']))
            if not self.confirmed(scope,actor):raise WorkerError('verification_missing')
            print('Verified four-country live preview',flush=True)

    def available(self):
        try:
            scope,actor=self.authorize()
            self.check(scope)
            if not self.confirmed(scope,actor):return None
            return dict(until=scope['valid_until'],remaining=max(0,scope['daily']-self.usage(scope)))
        except (WorkerError,ApiError,ws.WorkspaceError,ProviderError,ValueError,KeyError,OSError):
            return None


class Trial:
    """A separate, short foreground session. Never start on a GET or at host startup."""
    def __init__(self,service):
        self.online=Online(service.owner,service.connection,service.verify)
        self.lock=RLock()
        self.session=None

    def available(self):
        return self.online.available()

    def submit(self,key,body):
        from datetime import datetime,timedelta
        with self.lock:
            action=body.get('action')
            if action=='global_close' and set(body)=={'action','view'}:
                if self.session and self.session[0]==body['view']:self.session=None
                return dict(status='closed',operation_id=key)
            scope,actor=self.online.authorize()
            now=self.online.worker.clock()
            if action=='global_open' and body=={'action':'global_open','confirmed':True} and body['confirmed'] is True:
                template=self.online.confirmed(scope,actor)
                self.online.check(scope)
                if not template or self.online.usage(scope)>=scope['daily']:raise ApiError('trial_unavailable',403)
                until=min(now+timedelta(minutes=15),datetime.fromisoformat(scope['valid_until']))
                view=str(uuid4())
                self.session=(view,scope['revision'],until,template)
                return dict(status='ready',operation_id=key,view=view,until=until.isoformat())
            if action!='global_tile' or set(body)!={'action','view','z','x','y'}:raise ValueError('tile request')
            if not self.session or self.session[:2]!=(body['view'],scope['revision']) or now>=self.session[2]:
                raise ApiError('trial_expired',403)
            z,x,y=(body[k] for k in ('z','x','y'))
            tile_url(self.session[3],z,x,y)
            try:
                with ws.file_lock(self.online.owner.directory/'ofm-view.lock'):
                    data=self.online.read_remote(scope,actor,'view',lambda raw:base64.b64encode(raw).decode('ascii'),
                            template=self.session[3],coords=(z,x,y),request_key=key)
                return dict(operation_id=key,packet=data,remaining=max(0,scope['daily']-self.online.usage(scope)))
            except (ProviderError,WorkerError,ws.WorkspaceError,OSError,ValueError):
                self.session=None
                raise ApiError('trial_unavailable',503) from None
