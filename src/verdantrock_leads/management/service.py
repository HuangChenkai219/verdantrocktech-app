"""Transactional application management. Contains no enterprises or spend ledger.

Explicitly created in an isolated root. Never migrates the three historical stores.
Command + revision + audit commits atomically in this module's own database.
Exports call M1's public exporter; task budgets remain M2's public authority.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3
import re
from tempfile import TemporaryDirectory
from uuid import uuid4

from ..api.auth import ApiError, Principal
from ..lead_collection.contracts import fingerprint
from ..legacy_archive import RETIRED, is_d22_database
from ..worker.store import protect
from .contracts import EmployeeWrite, ConfigurationWrite, ExportRequest
from .standing_contracts import STANDING_REVISION_KINDS

REVISION = 'management0001'
SCHEMA = '''
CREATE TABLE management_version(version TEXT NOT NULL, bound_path TEXT NOT NULL);
CREATE TABLE objects(id TEXT PRIMARY KEY, kind TEXT NOT NULL, natural_key TEXT,
    owner TEXT NOT NULL, revision INTEGER NOT NULL, value TEXT NOT NULL,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, UNIQUE(kind,natural_key));
CREATE INDEX objects_kind ON objects(kind,created_at,id);
CREATE TABLE sessions(token_hash TEXT PRIMARY KEY, employee_id TEXT NOT NULL,
    expires_at TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE challenges(state_hash TEXT PRIMARY KEY, expires_at TEXT NOT NULL);
CREATE TABLE commands(actor TEXT NOT NULL, operation_id TEXT NOT NULL,
    digest TEXT NOT NULL, result TEXT NOT NULL, PRIMARY KEY(actor,operation_id));
CREATE TABLE audit(id INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT NOT NULL,
    target TEXT, action TEXT NOT NULL, result TEXT NOT NULL, at TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '{}');
'''


def stamp():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class ManagementService:
    def __init__(self, path: Path, *, isolated_root: Path, read_only=False, exclusive_writes=False):
        self.path=Path(path).resolve()
        self.read_only=read_only
        self.exclusive_writes=exclusive_writes
        if is_d22_database(self.path, 'management.sqlite3'):
            raise ValueError(RETIRED)
        root=Path(isolated_root).resolve()
        project=Path(__file__).resolve().parents[3]
        if (project/'data').is_relative_to(root) or not self.path.is_relative_to(root):
            raise ValueError('isolated_management_required')
        protect(self.path)
        if not self.path.is_file(): raise ValueError('management_not_initialized')
        with self.connect() as con:
            row=con.execute('SELECT * FROM management_version').fetchone()
            if row['version']!=REVISION or row['bound_path']!=str(self.path):
                raise ValueError('management_identity_mismatch')
        self.artifacts=self.path.parent/'managed_exports'
        if self.artifacts.exists() and self.artifacts.resolve()!=self.artifacts:
            raise ValueError('artifact_path_denied')

    @classmethod
    def create(cls, path: Path, *, isolated_root: Path):
        """Versioned initial schema only; exclusive create, no implicit upgrades."""
        path=Path(path).resolve();root=Path(isolated_root).resolve()
        if is_d22_database(path, 'management.sqlite3'):
            raise ValueError(RETIRED)
        project=Path(__file__).resolve().parents[3]
        if not path.is_relative_to(root) or (project/'data').is_relative_to(root):
            raise ValueError('isolated_management_required')
        protect(path);path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb'): pass
        with sqlite3.connect(path) as con:
            con.executescript(SCHEMA)
            con.execute('INSERT INTO management_version VALUES(?,?)',(REVISION,str(path)))
        return cls(path,isolated_root=root)

    @contextmanager
    def connect(self, write=False):
        if self.read_only and write:
            raise ValueError('management_read_only')
        if self.read_only and any(Path(str(self.path)+suffix).exists() for suffix in ('-wal','-shm','-journal')):
            raise ValueError('management_sidecar_present')
        mode='?mode=ro&immutable=1' if self.read_only else '?mode=rw'
        con=sqlite3.connect(self.path.as_uri()+mode,uri=True,timeout=10,isolation_level=None)
        con.row_factory=sqlite3.Row
        try:
            if not write: con.execute('PRAGMA query_only=ON')
            if write and self.exclusive_writes:
                # Short native field reviews acquire the write window before
                # reading evidence, avoiding lock upgrades behind live readers.
                con.execute('PRAGMA busy_timeout=30000')
                con.execute('BEGIN EXCLUSIVE')
            else:
                con.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield con
            con.commit()
        except BaseException:
            con.rollback();raise
        finally: con.close()

    @staticmethod
    def _row(row):
        if row is None: raise ApiError('not_found',404)
        return dict(id=row['id'],kind=row['kind'],owner=row['owner'],revision=str(row['revision']),
            value=json.loads(row['value']),created_at=row['created_at'],updated_at=row['updated_at'],
            effective=False)

    def get(self, identity, *, con=None):
        if con is None:
            with self.connect() as conn: return self.get(identity,con=conn)
        return self._row(con.execute('SELECT * FROM objects WHERE id=?',(identity,)).fetchone())

    def list(self, kind, *, owner=None, limit=50, offset=0):
        if not 1<=limit<=100 or not 0<=offset<=10000: raise ApiError('invalid_input',422)
        with self.connect() as con:
            sql='SELECT * FROM objects WHERE kind=?';args=[kind]
            if owner is not None: sql+=' AND owner=?';args.append(owner)
            rows=con.execute(sql+' ORDER BY created_at,id LIMIT ? OFFSET ?',args+[limit+1,offset]).fetchall()
            return dict(items=[self._row(r) for r in rows[:limit]],limit=limit,offset=offset,total=None,
                next_offset=offset+limit if len(rows)>limit else None,partial=False)

    @staticmethod
    def _audit(con,actor,target,action,result='success',detail=None):
        con.execute('INSERT INTO audit(actor,target,action,result,at,detail) VALUES(?,?,?,?,?,?)',
            (actor,target,action,result,stamp(),json.dumps(detail or {})))

    def _insert(self,con,kind,owner,value,natural=None):
        identity=str(uuid4());now=stamp()
        try:
            con.execute('INSERT INTO objects VALUES(?,?,?,?,?,?,?,?)',
                (identity,kind,natural,owner,0,json.dumps(value,ensure_ascii=False),now,now))
        except sqlite3.IntegrityError: raise ApiError('duplicate_identity',409) from None
        return self.get(identity,con=con)

    def _update(self,con,row,value):
        con.execute('UPDATE objects SET value=?, revision=revision+1, updated_at=? WHERE id=?',
            (json.dumps(value,ensure_ascii=False),stamp(),row['id']))
        return self.get(row['id'],con=con)

    def install_standing_revision_guards(self):
        """Opt-in additive M3 migration. The default service startup does not run it."""
        with self.connect(True) as con:
            kinds = ', '.join(f"'{kind}'" for kind in STANDING_REVISION_KINDS)
            for event in ('UPDATE', 'DELETE'):
                con.execute(f"""CREATE TRIGGER IF NOT EXISTS standing_revision_no_{event.lower()}
                    BEFORE {event} ON objects WHEN OLD.kind IN ({kinds})
                    BEGIN SELECT RAISE(ABORT, 'standing_revision_immutable'); END""")

    def _actor(self, con, actor, *, admin=False):
        row=self.get(actor.employee_id,con=con)
        v=row['value']
        if row['kind']!='employee' or not v['enabled'] or v['role']!=actor.role or v['countries']!=actor.countries:
            raise ApiError('unauthenticated',401)
        if admin and v['role']!='admin': raise ApiError('forbidden',403)
        return row

    def _command(self,actor,key,revision,action,target,payload,work,*,admin=False):
        if not isinstance(key,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,100}',key):
            raise ApiError('invalid_input',422)
        try:
            return self._execute_command(actor,key,revision,action,target,payload,work,admin=admin)
        except ApiError as exc:
            # The failed business transaction rolls back first. Failure audit is
            # append-only and excludes request bodies, credentials and source data.
            with self.connect(True) as con:
                self._audit(con,actor.employee_id,target,action,exc.code)
            raise

    def _execute_command(self,actor,key,revision,action,target,payload,work,*,admin=False):
        value_hash=fingerprint(dict(action=action,target=target,payload=payload,revision=revision))
        with self.connect(True) as con:
            self._actor(con,actor,admin=admin)
            old=con.execute('SELECT * FROM commands WHERE actor=? AND operation_id=?',(actor.employee_id,key)).fetchone()
            if old:
                if old['digest']!=value_hash: raise ApiError('operation_conflict',409)
                stored=json.loads(old['result'])
                return stored['result'] if stored.get('_system_receipt_v1') is True else stored
            row=self.get(target,con=con) if target else None
            if row and revision!=row['revision']: raise ApiError('revision_conflict',409)
            result=work(con,row)
            detail={k:result[k] for k in ('revision',) if k in result}
            if action.startswith('authorization_') and action!='authorization_request':
                detail.update(reason=payload['reason'],status=result['value']['status'])
            result_code='success'
            if action=='export_requested':
                v=result['value'];detail.update(mode=v['request']['mode'],scope=v['request']['query'],status=v['status'],
                    exported_records=v.get('receipt',{}).get('exported_records'),selected_records=v.get('receipt',{}).get('selected_records'))
                result_code=v.get('error_code','success')
            self._audit(con,actor.employee_id,result.get('id',target),action,result_code,detail=detail)
            for item in result.get('items',[]):
                self._audit(con,actor.employee_id,item['id'],action,detail={'revision':item['revision']})
            # Versioned data in the existing command journal; no store migration.
            # Ordinary API callers retain their existing result shape.
            stored=(dict(_system_receipt_v1=True,status='committed',operation_id=key,
                actor=actor.employee_id,action=action,target=target,result=result)
                if action in {'profile_update','notification_read','logout','sessions_revoke'} else result)
            con.execute('INSERT INTO commands VALUES(?,?,?,?)',(actor.employee_id,key,value_hash,json.dumps(stored)))
            return result

    def system_operation(self,actor,key):
        """An authenticated actor can reconcile only their own current-user commands."""
        with self.connect() as con:
            self._actor(con,actor)
            row=con.execute('SELECT result FROM commands WHERE actor=? AND operation_id=?',
                (actor.employee_id,key)).fetchone()
            if row is None: raise ApiError('not_found',404)
            value=json.loads(row['result'])
            if (value.get('_system_receipt_v1') is not True or value.get('actor')!=actor.employee_id
                    or value.get('operation_id')!=key or value.get('action') not in
                    {'profile_update','notification_read','logout','sessions_revoke'}):
                raise ApiError('not_found',404)
            return {k:v for k,v in value.items() if k!='_system_receipt_v1'}

    def bootstrap_employee(self, body: EmployeeWrite):
        """Offline isolated provisioning only, not an unauthenticated HTTP API."""
        with self.connect(True) as con:
            value=body.model_dump(mode='json');value['preferences']={}
            row=self._insert(con,'employee','system',value,fingerprint(dict(issuer=body.issuer,subject=body.subject)))
            self._audit(con,'isolated_provisioner',row['id'],'employee_provisioned')
            return row

    def employee_write(self,actor,key,body:EmployeeWrite,identity=None,revision=None):
        def work(con,row):
            if set(body.countries)-set(actor.countries): raise ApiError('scope_forbidden',403)
            value=body.model_dump(mode='json')
            if row:
                if row['kind']!='employee': raise ApiError('not_found',404)
                old=row['value']
                if (old['issuer'],old['subject'])!=(body.issuer,body.subject):
                    raise ApiError('identity_immutable',409)
                if old['role']=='admin' and old['enabled'] and (body.role!='admin' or not body.enabled):
                    admins=[json.loads(r[0]) for r in con.execute("SELECT value FROM objects WHERE kind='employee'")]
                    if sum(r['enabled'] and r['role']=='admin' for r in admins)<=1:
                        raise ApiError('last_admin',409)
                value['preferences']=old.get('preferences',{})
                if any(old[k]!=value[k] for k in ('role','enabled','countries')):
                    con.execute('UPDATE sessions SET revoked=1 WHERE employee_id=?',(row['id'],))
                return self._update(con,row,value)
            value['preferences']={}
            if body.issuer.startswith('https://work.weixin.qq.com/corp/'):
                from .wecom import member_id
                canonical=member_id(dict(errcode=0,userid=body.subject))
                for existing in con.execute("SELECT value FROM objects WHERE kind='employee'"):
                    prior=json.loads(existing['value'])
                    if prior['issuer']==body.issuer and prior['subject'].lower()==canonical:
                        raise ApiError('duplicate_identity',409)
            return self._insert(con,'employee',actor.employee_id,value,fingerprint(dict(issuer=body.issuer,subject=body.subject)))
        return self._command(actor,key,revision,'employee_write',identity,body.model_dump(mode='json'),work,admin=True)

    def revoke_employee_sessions(self,actor,key,revision,identity):
        def work(con,row):
            if row['kind']!='employee': raise ApiError('not_found',404)
            con.execute('UPDATE sessions SET revoked=1 WHERE employee_id=?',(identity,))
            return dict(id=identity,revoked=True)
        return self._command(actor,key,revision,'employee_sessions_revoked',identity,{},work,admin=True)

    def challenge(self):
        state=secrets.token_urlsafe(32);now=stamp()
        with self.connect(True) as con:
            con.execute('DELETE FROM challenges WHERE expires_at<=?',(now,))
            if con.execute('SELECT count(*) FROM challenges').fetchone()[0]>=64: raise ApiError('login_rate_limit',429)
            con.execute('INSERT INTO challenges VALUES(?,?)',(digest(state),(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat()))
        return dict(state=state,adapter='isolated_fixture',production_auth_configured=False,expires_in=300)

    def login(self, state, code, adapter):
        with self.connect(True) as con:
            challenge=con.execute('SELECT * FROM challenges WHERE state_hash=?',(digest(state),)).fetchone()
            if not challenge or challenge['expires_at']<=stamp(): raise ApiError('unauthenticated',401)
            # Commit consumption even when the subsequent code fails: no replayable challenge.
            con.execute('DELETE FROM challenges WHERE state_hash=?',(digest(state),))
        try:
            identity=adapter.consume(code)
        except ApiError:
            with self.connect(True) as con: self._audit(con,'unknown',None,'login','denied')
            raise
        if identity.issuer!=adapter.issuer: raise ApiError('unauthenticated',401)
        return self.verified_session(identity)

    def verified_session(self,identity):
        """Trusted adapter output only; no HTTP endpoint accepts arbitrary claims."""
        from .identity import VerifiedIdentity
        if type(identity) is not VerifiedIdentity: raise ApiError('unauthenticated',401)
        with self.connect(True) as con:
            row=con.execute("SELECT * FROM objects WHERE kind='employee' AND natural_key=?",
                (fingerprint(dict(issuer=identity.issuer,subject=identity.subject)),)).fetchone()
            if row is None or not json.loads(row['value'])['enabled']:
                self._audit(con,'unknown',None,'login','denied')
                failure=True
            else:
                failure=False;token=secrets.token_urlsafe(48)
                expires=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()
                con.execute('INSERT INTO sessions VALUES(?,?,?,0)',(digest(token),row['id'],expires))
                self._audit(con,row['id'],row['id'],'login')
        if failure: raise ApiError('unauthenticated',401)
        return dict(access_token=token,token_type='bearer',expires_at=expires,development_only=True)

    def authenticate(self,token):
        if not 32<=len(token)<=256: return None
        with self.connect() as con:
            session=con.execute('SELECT * FROM sessions WHERE token_hash=?',(digest(token),)).fetchone()
            if not session or session['revoked'] or session['expires_at']<=stamp(): return None
            row=self.get(session['employee_id'],con=con);v=row['value']
            if not v['enabled']: return None
            return Principal(employee_id=row['id'],role=v['role'],countries=v['countries'])

    def wecom_identity(self,identity):
        """Resolve official case-insensitive UserID without rewriting/merging UUIDs."""
        from .identity import VerifiedIdentity
        from .wecom import member_id
        if type(identity) is not VerifiedIdentity:raise ApiError('unauthenticated',401)
        canonical=member_id(dict(errcode=0,userid=identity.subject));matches=[]
        with self.connect() as con:
            for row in con.execute("SELECT value FROM objects WHERE kind='employee'"):
                value=json.loads(row['value'])
                if value['issuer']==identity.issuer and value['subject'].lower()==canonical:matches.append(value)
        if len(matches)!=1:
            with self.connect(True) as con:self._audit(con,'unknown',None,'wecom_mapping','denied')
            raise ApiError('unauthenticated',401)
        return VerifiedIdentity(identity.issuer,matches[0]['subject'])

    def wecom_verified_session(self,identity):
        return self.verified_session(self.wecom_identity(identity))

    def identity_http_audit(self,receipt):
        """Only trusted gateway metadata; no bodies, headers, URLs or identities."""
        from uuid import UUID
        from .wecom_gateway import SAFE_CATEGORIES
        import math
        if set(receipt)!={'request_id','operation','synthetic','elapsed_seconds','http_status','response_bytes','category','api_code'}:
            raise ApiError('identity_audit_schema',500)
        UUID(receipt['request_id'])
        if (receipt['operation'] not in {'gettoken','getuserinfo','member'} or receipt['category'] not in SAFE_CATEGORIES or
            type(receipt['synthetic']) is not bool or type(receipt['response_bytes']) is not int or not 0<=receipt['response_bytes']<=65536 or
            type(receipt['elapsed_seconds']) not in {float,int} or not math.isfinite(receipt['elapsed_seconds']) or not 0<=receipt['elapsed_seconds']<=3600 or
            receipt['http_status'] is not None and (type(receipt['http_status']) is not int or not 100<=receipt['http_status']<=599) or
            receipt['api_code'] is not None and (type(receipt['api_code']) is not int or not -2147483648<=receipt['api_code']<=2147483647)):
            raise ApiError('identity_audit_schema',500)
        with self.connect(True) as con:self._audit(con,'identity_gateway',None,'identity_http',detail=receipt)

    def logout(self,actor,key,revision,token,all_sessions=False):
        def work(con,row):
            if all_sessions:
                con.execute('UPDATE sessions SET revoked=1 WHERE employee_id=?',(actor.employee_id,))
            else: con.execute('UPDATE sessions SET revoked=1 WHERE token_hash=?',(digest(token),))
            return dict(id=row['id'],revoked=True,all_sessions=all_sessions)
        return self._command(actor,key,revision,'sessions_revoke' if all_sessions else 'logout',actor.employee_id,
            dict(session_hash=digest(token)),work)

    def profile(self,actor,key,revision,body):
        def work(con,row):
            v=dict(row['value']);v['display_name']=body.display_name
            v['preferences']=body.model_dump(exclude={'display_name'})
            return self._update(con,row,v)
        return self._command(actor,key,revision,'profile_update',actor.employee_id,body.model_dump(),work)

    def configuration(self,actor,key,bodies,identity=None,revision=None):
        def work(con,row):
            items=[]
            for body in bodies:
                kind='configuration:'+body.kind;v=body.value
                code=v.get('country_code',v.get('code') if body.kind=='country' else None)
                if code and code not in actor.countries: raise ApiError('scope_forbidden',403)
                if v.get('parent_id'):
                    parent=self.get(v['parent_id'],con=con)
                    if parent['kind']!='configuration:region' or parent['value']['country_code']!=code or parent['id']==identity:
                        raise ApiError('invalid_parent',422)
                    # Parent identity is immutable after creation; cycles cannot be introduced.
                    if row and v['parent_id']!=row['value'].get('parent_id'): raise ApiError('identity_immutable',409)
                natural_value={k:v.get(k) for k in {
                    'country':['code'],'region':['country_code','key'],'industry':['key'],
                    'keyword':['country_code','industry','language'],'search_rule':['country_code','region','industry'],
                    'provider':['provider','country_code','region','industry'],
                    'execution_policy':['country_code','region','industry']}[body.kind]}
                natural=fingerprint(natural_value)
                if row:
                    old=con.execute('SELECT natural_key FROM objects WHERE id=?',(row['id'],)).fetchone()[0]
                    if row['kind']!=kind or natural!=old: raise ApiError('identity_immutable',409)
                    items.append(self._update(con,row,v))
                else: items.append(self._insert(con,kind,actor.employee_id,v,natural))
            return items[0] if len(bodies)==1 else dict(items=items)
        return self._command(actor,key,revision,'configuration_write',identity,
            [b.model_dump() for b in bodies],work,admin=True)

    def configuration_operation(self,actor,key):
        """Read only this administrator's existing configuration command receipt."""
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,100}',key):raise ApiError('invalid_input',422)
        with self.connect() as con:
            self._actor(con,actor,admin=True)
            row=con.execute('SELECT result FROM commands WHERE actor=? AND operation_id=?',(actor.employee_id,key)).fetchone()
            if row is None:return dict(state='not_found',operation_id=key,receipt=None)
            receipt=json.loads(row['result']);items=receipt.get('items',[receipt])
            if not items or any(not str(item.get('kind','')).startswith('configuration:') for item in items):
                raise ApiError('forbidden',403)
            return dict(state='persisted',operation_id=key,receipt=receipt)

    def request_authorization(self,actor,key,body):
        if body.scope.country_code not in actor.countries: raise ApiError('scope_forbidden',403)
        def work(con,row):
            return self._insert(con,'authorization_request',actor.employee_id,
                dict(request=body.model_dump(mode='json'),status='pending',executable=False,authorization_id=None))
        return self._command(actor,key,None,'authorization_request',None,body.model_dump(mode='json'),work)

    def decision(self,actor,key,revision,identity,body):
        def work(con,row):
            if row['kind']!='authorization_request': raise ApiError('not_found',404)
            value=dict(row['value']);status=value['status']
            if ((body.action in {'approve','reject'} and status!='pending') or
                    (body.action=='revoke' and status not in {'pending','approved_non_executable'})):
                raise ApiError('invalid_transition',409)
            if body.action=='approve' and row['owner']==actor.employee_id: raise ApiError('self_approval_denied',403)
            if value['request']['scope']['country_code'] not in actor.countries: raise ApiError('scope_forbidden',403)
            value.update(status={'approve':'approved_non_executable','reject':'rejected','revoke':'revoked'}[body.action],
                reviewer=actor.employee_id,reason=body.reason,decided_at=stamp())
            return self._update(con,row,value)
        return self._command(actor,key,revision,'authorization_'+body.action,identity,body.model_dump(),work,admin=True)

    def owned(self,actor,identity,kind):
        row=self.get(identity)
        if row['kind']!=kind or row['owner']!=actor.employee_id: raise ApiError('not_found',404)
        return row

    def export(self,actor,key,body:ExportRequest,leads):
        allowed=actor.role in ({'admin','researcher'} if body.mode=='review' else {'admin','sales'})
        denial='forbidden' if not allowed else 'scope_forbidden' if body.query.country_code not in actor.countries else None
        if denial:
            with self.connect(True) as con:
                self._actor(con,actor)
                self._audit(con,actor.employee_id,None,'export_requested',denial,dict(mode=body.mode,scope=body.query.model_dump(mode='json')))
            raise ApiError(denial,403)
        self.artifacts.mkdir(exist_ok=True)
        if self.artifacts.resolve()!=self.artifacts: raise ApiError('artifact_path_denied',403)
        def work(con,row):
            value=dict(request=body.model_dump(mode='json'),status='processing',operation_id=key,
                expires_at=(datetime.now(timezone.utc)+timedelta(seconds=body.expires_in_seconds)).isoformat())
            job=self._insert(con,'export',actor.employee_id,value)
            target=self.artifacts/(job['id']+'.csv')
            try:
                receipt=leads.export(body.query,target,mode=body.mode)
                value.update(status='completed',receipt=receipt,sha256=hashlib.sha256(target.read_bytes()).hexdigest())
                if body.mode=='sales' and receipt['exported_records']==0:
                    value.update(status='failed',error_code='sales_not_eligible')
            except Exception as exc:
                # Only fixed safe failure codes, never source content or exception text.
                code=getattr(exc,'code','export_failed')
                if code not in {'rights_denied','export_denied','resource_limit'}: code='export_failed'
                value.update(status='failed',error_code=code)
            finally:
                # No durable CSV cache. Regenerate only while current rights and
                # sales gates permit it; the persisted job contains statistics/hash.
                if target.is_file(): target.unlink()
            return self._update(con,job,value)
        return self._command(actor,key,None,'export_requested',None,body.model_dump(mode='json'),work)

    def export_operation(self,actor,key):
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,100}',key):raise ApiError('invalid_input',422)
        with self.connect() as con:
            self._actor(con,actor)
            row=con.execute('SELECT result FROM commands WHERE actor=? AND operation_id=?',(actor.employee_id,key)).fetchone()
            if row is None:return dict(state='not_found',operation_id=key,receipt=None)
            receipt=json.loads(row['result'])
            if not (receipt.get('kind')=='export' or receipt.get('operation_kind')=='export_download'):
                raise ApiError('forbidden',403)
            return dict(state='persisted',operation_id=key,receipt=receipt)

    def export_history(self,actor,*,limit=50,offset=0):
        if not 1<=limit<=100 or not 0<=offset<=10000:raise ApiError('invalid_input',422)
        with self.connect() as con:
            self._actor(con,actor)
            rows=con.execute("SELECT * FROM audit WHERE actor=? AND action IN ('export_requested','export_download') ORDER BY id DESC LIMIT ? OFFSET ?",(actor.employee_id,limit+1,offset)).fetchall()
            return dict(items=[dict(dict(r),detail=json.loads(r['detail'])) for r in rows[:limit]],limit=limit,offset=offset,total=None,
                next_offset=offset+limit if len(rows)>limit else None,partial=False)

    def _download_projection(self,actor,identity,leads):
        row=self.owned(actor,identity,'export');v=row['value'];body=ExportRequest.model_validate(v['request'])
        if actor.role not in ({'admin','researcher'} if body.mode=='review' else {'admin','sales'}): raise ApiError('forbidden',403)
        if body.query.country_code not in actor.countries: raise ApiError('scope_forbidden',403)
        if v['expires_at']<=stamp(): raise ApiError('export_expired',410)
        if v['status']!='completed': raise ApiError('export_not_ready',409)
        # Regenerate using current source rights, verification gates and data. Never
        # serve a stale cached file after permissions or sales eligibility change.
        with TemporaryDirectory(dir=self.artifacts) as directory:
            target=Path(directory)/'projection.csv'
            leads.export(body.query,target,mode=body.mode)
            content=target.read_bytes()
        if hashlib.sha256(content).hexdigest()!=v['sha256']: raise ApiError('export_changed',409)
        return row,v,content

    def download(self,actor,identity,leads,*,operation_key=None):
        try:
            row,v,content=self._download_projection(actor,identity,leads)
        except Exception as exc:
            code=getattr(exc,'code','export_failed')
            if code not in {'not_found','forbidden','scope_forbidden','export_expired','export_not_ready',
                    'rights_denied','export_denied','export_changed','resource_limit'}:code='export_failed'
            with self.connect(True) as con:
                self._actor(con,actor)
                self._audit(con,actor.employee_id,identity,'export_download',code)
            raise
        if operation_key is not None:
            def work(con,row):
                return dict(operation_kind='export_download',operation_id=operation_key,export_id=identity,status='download_ready',
                    sha256=v['sha256'],bytes=len(content),exported_records=v['receipt']['exported_records'],at=stamp())
            self._command(actor,operation_key,row['revision'],'export_download',identity,dict(sha256=v['sha256']),work)
        else:
            with self.connect(True) as con:
                self._actor(con,actor);self._audit(con,actor.employee_id,identity,'export_download')
        return content

    def audit(self,*,target=None,limit=50,offset=0):
        with self.connect() as con:
            sql='SELECT * FROM audit';args=[]
            if target is not None: sql+=' WHERE target=?';args.append(target)
            rows=con.execute(sql+' ORDER BY id DESC LIMIT ? OFFSET ?',args+[limit+1,offset]).fetchall()
            return dict(items=[dict(dict(r),detail=json.loads(r['detail'])) for r in rows[:limit]],limit=limit,offset=offset,total=None,
                next_offset=offset+limit if len(rows)>limit else None,partial=False)

    def notify(self,employee_id,event,resource_id):
        """Local application hook; no external delivery or free-form source payload."""
        if event not in {'task_completed','task_failed','authorization_expiring','budget_warning'}:
            raise ValueError('invalid_notification')
        from uuid import UUID
        UUID(resource_id)
        with self.connect(True) as con:
            employee=self.get(employee_id,con=con)
            if employee['kind']!='employee': raise ApiError('not_found',404)
            natural=fingerprint(dict(employee_id=employee_id,event=event,resource_id=resource_id))
            old=con.execute("SELECT * FROM objects WHERE kind='notification' AND natural_key=?",(natural,)).fetchone()
            if old: return self._row(old)
            return self._insert(con,'notification',employee_id,dict(event=event,resource_id=resource_id,read=False),natural)

    def read_notification(self,actor,key,revision,identity):
        def work(con,row):
            if row['kind']!='notification' or row['owner']!=actor.employee_id: raise ApiError('not_found',404)
            return self._update(con,row,dict(row['value'],read=True))
        return self._command(actor,key,revision,'notification_read',identity,{},work)
