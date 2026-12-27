"""Owner-only manual places. Never retain search history, routes or device fixes."""
from hashlib import sha256
from math import isfinite
import os
from uuid import uuid4

import d4_workspaces as ws
from dev_company_records import encode,seal,unseal
from verdantrock_leads.api.auth import ApiError

FILE='map-book-v1.dpapi'
COLORS=('green','blue','amber','plum','rose')


def _scope(service):
    scope,user=service.authorize()
    if (user.role!='admin' or user.employee_id!=scope['binding']['owner']
            or not {'internal_basemap','manual_correction'}<=set(scope['actions'])):
        raise ApiError('scope_forbidden',403)
    home=service.owner.directory
    return ws.safe_path(home/FILE),'manual-map-v1:'+home.name+':'+user.employee_id


def _read(path,binding):
    if path.exists():return unseal(path,binding)
    return dict(revision=0,layers=[dict(id='default',name='常用地点',color='blue',visible=True)],
                marks=[],operations={})


def public(book):
    return {k:book[k] for k in ('revision','layers','marks')}


def read(service):
    return public(_read(*_scope(service)))


def _name(value):
    if not isinstance(value,str) or not 1<=len(value.strip())<=64 or not value.isprintable():
        raise ValueError('invalid map label')
    return value.strip()


def change(book,key,body):
    if body.get('action')!='notebook' or type(body.get('revision')) is not int:raise ValueError('request')
    if body['revision']!=book['revision']:raise ApiError('revision_conflict',409)
    op=body.get('command')
    def check(*args):
        if set(body)!={'action','revision','command',*args}:raise ValueError('fields')
    layers={layer['id']:layer for layer in book['layers']}
    marks={mark['id']:mark for mark in book['marks']}
    identity=body.get('id')
    if op=='layer':
        check('id','name','color','visible')
        title=_name(body['name'])
        if body['color'] not in COLORS or type(body['visible']) is not bool:raise ValueError('style')
        if any(s['name'].casefold()==title.casefold() and s['id']!=identity for s in layers.values()):
            raise ApiError('duplicate_layer',409)
        if identity is None:
            if len(layers)>=24:raise ValueError('layer limit')
            identity=key
        elif not isinstance(identity,str) or identity not in layers:raise ValueError('layer')
        layers[identity]=dict(id=identity,name=title,color=body['color'],visible=body['visible'])
    elif op=='remove_layer':
        check('id')
        if not isinstance(identity,str) or identity=='default' or identity not in layers:raise ValueError('layer')
        if any(m['layer']==identity for m in marks.values()):raise ApiError('layer_not_empty',409)
        del layers[identity]
    elif op=='mark':
        check('id','name','layer','point')
        xy=body['point']
        if not isinstance(body['layer'],str) or body['layer'] not in layers:raise ValueError('layer')
        if (not isinstance(xy,list) or len(xy)!=2 or any(type(v) not in (int,float) or not isfinite(v) for v in xy)
                or not -180<=xy[0]<=180 or not -85<=xy[1]<=85):raise ValueError('coordinate')
        if identity is None:
            if len(marks)>=500:raise ValueError('marker limit')
            identity=key
        elif not isinstance(identity,str) or identity not in marks:raise ValueError('mark')
        marks[identity]=dict(id=identity,name=_name(body['name']),layer=body['layer'],point=[round(v,7) for v in xy])
    elif op=='remove_mark':
        check('id')
        if not isinstance(identity,str) or identity not in marks:raise ValueError('mark')
        del marks[identity]
    else:raise ValueError('command')
    book.update(revision=book['revision']+1,marks=list(marks.values()),layers=list(layers.values()))


def save(service,key,body):
    path,binding=_scope(service)
    with ws.file_lock(path.with_suffix('.lock')):
        book=_read(path,binding)
        previous=book['operations'].get(key)
        digest=sha256(encode(body)).hexdigest()
        if previous:
            if previous!=digest:raise ApiError('revision_conflict',409)
        else:
            change(book,key,body)
            book['operations'][key]=digest
            if len(book['operations'])>128:
                # The revision fence also rejects a replay after eviction.
                del book['operations'][next(k for k in book['operations'] if k!=key)]
            temp=path.with_suffix('.'+str(uuid4())+'.tmp')
            try:
                seal(temp,binding,book)
                if _scope(service)!=(path,binding):raise ApiError('scope_forbidden',403)
                os.replace(temp,path)
            finally:
                if temp.is_file() and not temp.is_symlink():temp.unlink()
        return dict(status='committed',operation_id=key,book=public(book))
