"""Windows-local Owner governance in the existing management journal.

The host signature is a native trust boundary, not an external identity claim.
No caller-selected fixture flag or employee UUID can establish an Owner.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import base64
import ctypes
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
from uuid import UUID

from ..api.auth import ApiError, Principal
from ..lead_collection.contracts import fingerprint
from ..legacy_archive import RETIRED, is_d22_archive
from .service import digest
from .standing_contracts import STANDING_ACTIONS

ISSUER = 'https://local-owner.verdantrock/windows'
ENDPOINT = b'POST\n/v1/owner/control\n'
ACTIONS = {'enroll', 'reauth', 'activate_policy', 'migrate', 'source_review',
           'seal', 'worker_execution', 'execute_seal', 'execute_worker', 'revoke'}
EFFECT_ACTIONS = {'migrate','execute_seal','execute_worker'}
HEX = re.compile(r'^[a-f0-9]{64}$')


@dataclass(frozen=True)
class HostBinding:
    key: bytes
    workspace_path: Path
    sid_sha256: str
    native_exe_sha256: str

    def __post_init__(self):
        if (len(self.key) != 32 or not HEX.fullmatch(self.sid_sha256)
                or not HEX.fullmatch(self.native_exe_sha256)
                or Path(self.workspace_path).resolve() != Path(self.workspace_path)):
            raise ValueError('owner_host_binding_invalid')


class _DPAPIBlob(ctypes.Structure):
    # crypt32's ctypes functions are shared by every thread. The pointer type
    # must stay identical across concurrent directory, map and maintenance reads.
    _fields_ = [('size', ctypes.c_uint32), ('data', ctypes.POINTER(ctypes.c_ubyte))]


def _unprotect(data: bytes, entropy: bytes) -> bytes:
    if os.name != 'nt':
        raise ValueError('owner_windows_required')
    from ctypes import wintypes

    Blob = _DPAPIBlob
    source = ctypes.create_string_buffer(data)
    salt = ctypes.create_string_buffer(entropy)
    incoming = Blob(len(data), ctypes.cast(source, ctypes.POINTER(ctypes.c_ubyte)))
    extra = Blob(len(entropy), ctypes.cast(salt, ctypes.POINTER(ctypes.c_ubyte)))
    output = Blob()
    crypt = ctypes.windll.crypt32.CryptUnprotectData
    crypt.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob),
                      ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    crypt.restype = wintypes.BOOL
    if not crypt(ctypes.byref(incoming), None, ctypes.byref(extra), None, None, 1, ctypes.byref(output)):
        raise ValueError('owner_host_unprotect_failed')
    try:
        return ctypes.string_at(output.data, output.size)
    finally:
        ctypes.windll.kernel32.LocalFree(output.data)


def load_host_binding(workspace: Path) -> HostBinding:
    """Load only the fixed, current-Windows-user DPAPI host binding."""
    workspace = Path(workspace).resolve(strict=True)
    if is_d22_archive(workspace):
        raise ValueError(RETIRED)
    path = workspace/'owner-host.json'
    if path.is_symlink() or path.resolve() != path or path.stat().st_size > 16384:
        raise ValueError('owner_host_path_denied')
    outer = json.loads(path.read_text(encoding='utf-8-sig'))
    if set(outer) != {'version', 'protected_key'} or outer['version'] != 1:
        raise ValueError('owner_host_binding_invalid')
    inner = json.loads(_unprotect(base64.b64decode(outer['protected_key'], validate=True),
                                  b'VerdantRock.OwnerHost.v1'))
    if (set(inner) != {'version','key_hex','workspace_path','sid_sha256','native_exe_sha256'}
            or inner['version'] != 1 or Path(inner['workspace_path']) != workspace):
        raise ValueError('owner_host_workspace_mismatch')
    if inner['sid_sha256'] != current_windows_sid_sha256():
        raise ValueError('owner_host_sid_mismatch')
    return HostBinding(bytes.fromhex(inner['key_hex']), workspace,
                       inner['sid_sha256'], inner['native_exe_sha256'])


def sign_control(binding: HostBinding, raw_body: bytes) -> str:
    return hmac.new(binding.key, ENDPOINT+raw_body, hashlib.sha256).hexdigest()


def current_windows_sid_sha256():
    """Hash current TokenUser SID; usernames and credentials never enter receipts."""
    if os.name != 'nt': raise ValueError('owner_windows_required')
    from ctypes import wintypes
    advapi=ctypes.WinDLL('advapi32',use_last_error=True)
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetCurrentProcess.restype=wintypes.HANDLE
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    kernel.LocalFree.argtypes=[ctypes.c_void_p]
    advapi.OpenProcessToken.argtypes=[wintypes.HANDLE,wintypes.DWORD,ctypes.POINTER(wintypes.HANDLE)]
    advapi.GetTokenInformation.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD)]
    advapi.ConvertSidToStringSidW.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_void_p)]
    token=wintypes.HANDLE()
    if not advapi.OpenProcessToken(kernel.GetCurrentProcess(),8,ctypes.byref(token)):
        raise ValueError('owner_windows_identity_unavailable')
    try:
        size=wintypes.DWORD()
        advapi.GetTokenInformation(token,1,None,0,ctypes.byref(size))
        if not 0<size.value<=65536: raise ValueError('owner_windows_identity_unavailable')
        buffer=ctypes.create_string_buffer(size.value)
        if not advapi.GetTokenInformation(token,1,buffer,size,ctypes.byref(size)):
            raise ValueError('owner_windows_identity_unavailable')
        pointer=ctypes.cast(buffer,ctypes.POINTER(ctypes.c_void_p))[0]
        text=ctypes.c_void_p()
        if not advapi.ConvertSidToStringSidW(pointer,ctypes.byref(text)):
            raise ValueError('owner_windows_identity_unavailable')
        try: return hashlib.sha256(ctypes.wstring_at(text).encode('utf-8')).hexdigest()
        finally: kernel.LocalFree(text)
    finally: kernel.CloseHandle(token)


def _date(value):
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if result.tzinfo is None: raise ValueError()
        return result
    except (ValueError, TypeError, AttributeError):
        raise ApiError('invalid_input', 422) from None


class OwnerRuntime:
    def __init__(self, service, host_binding: HostBinding, business=None, *,
                 policy_document_sha256, code_sha256, clock=None, standing_manifests=(),
                 local_identity_enabled=True):
        if not all(HEX.fullmatch(v) for v in (policy_document_sha256, code_sha256)):
            raise ValueError('owner_policy_binding_invalid')
        if not service.path.is_relative_to(host_binding.workspace_path):
            raise ValueError('owner_workspace_mismatch')
        self.service = service
        self.host_binding = host_binding
        self.business = business
        self.policy_document_sha256 = policy_document_sha256
        self.code_sha256 = code_sha256
        self.local_identity_enabled = local_identity_enabled
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.standing = None
        if standing_manifests:
            from .standing import StandingManagement
            self.standing = StandingManagement(self, standing_manifests)

    def _owner(self, con):
        return next((self.service._row(r) for r in con.execute(
            "SELECT * FROM objects WHERE kind='owner_identity' AND natural_key='windows-owner-v1'")), None)

    def _actor(self, bearer, *, fresh=False, con=None):
        if con is None:
            with self.service.connect() as conn:
                return self._actor(bearer, fresh=fresh, con=conn)
        owner = self._owner(con)
        session = con.execute('SELECT * FROM sessions WHERE token_hash=?', (digest(bearer or ''),)).fetchone()
        if (owner is None or session is None or session['revoked']
                or _date(session['expires_at']) <= self.clock()
                or session['employee_id'] != owner['value']['employee_id']):
            raise ApiError('owner_session_required', 401)
        v = owner['value']
        row = self.service.get(session['employee_id'], con=con)
        employee = row['value']
        if (v.get('revoked') or employee.get('issuer') != ISSUER
                or employee.get('subject') != self.host_binding.sid_sha256
                or not employee.get('enabled') or employee.get('role') != 'admin'):
            raise ApiError('owner_identity_invalid', 403)
        if fresh and _date(v['fresh_auth_until']) <= self.clock():
            raise ApiError('owner_fresh_auth_required', 401)
        return Principal(employee_id=row['id'], role='admin', countries=employee['countries'])

    def _ensure_owner(self, con, actor):
        owner = self._owner(con)
        if owner is None or owner['value']['employee_id'] != actor.employee_id or owner['value'].get('revoked'):
            raise ApiError('owner_identity_invalid', 403)
        row = self.service._actor(con, actor, admin=True)
        if row['value']['issuer'] != ISSUER or row['value']['subject'] != self.host_binding.sid_sha256:
            raise ApiError('owner_identity_invalid', 403)
        return owner

    def validate_policy(self, con, policy_id, actor=None):
        row = self.service.get(policy_id, con=con)
        v = row['value']
        owner = self._owner(con)
        if (row['kind'] != 'owner_policy' or owner is None or owner['value'].get('revoked')
                or v.get('revoked') or v.get('emergency_stopped')
                or v.get('owner_employee_id') != owner['value']['employee_id']
                or v.get('document_sha256') != self.policy_document_sha256
                or v.get('code_sha256') != self.code_sha256
                or v.get('external_requirement') != 'no_external_dual_identified'
                or _date(v['valid_until']) <= self.clock()):
            raise ApiError('owner_policy_inactive', 403)
        if actor is not None: self._ensure_owner(con, actor)
        employee = self.service.get(v['owner_employee_id'], con=con)['value']
        if (not employee.get('enabled') or employee.get('issuer') != ISSUER
                or employee.get('subject') != self.host_binding.sid_sha256 or employee.get('role') != 'admin'
                or 'SG' not in employee.get('countries',[])):
            raise ApiError('owner_policy_inactive', 403)
        return row

    def require_policy(self, actor, *, con=None):
        if con is None:
            with self.service.connect() as conn: return self.require_policy(actor, con=conn)
        self._ensure_owner(con, actor)
        row = con.execute("SELECT id FROM objects WHERE kind='owner_policy' AND natural_key='single_owner_governance.v1'").fetchone()
        if row is None: raise ApiError('owner_policy_inactive', 403)
        return self.validate_policy(con, row['id'], actor)

    def validate_decision(self, con, identity, action, subject_sha, actor=None):
        row = self.service.get(identity, con=con); v = row['value']
        policy = self.validate_policy(con, v.get('policy_id'), actor)
        if (row['kind'] != 'owner_decision' or v.get('action') != action
                or v.get('subject_sha256') != subject_sha or v.get('revoked')
                or v.get('policy_revision') != policy['revision']
                or v.get('owner_employee_id') != policy['value']['owner_employee_id']
                or _date(v['valid_until']) <= self.clock()):
            raise ApiError('owner_decision_inactive', 403)
        return row

    def require_decision(self, actor, decision_id, action, subject_sha256=None, subject_revision=None, *, con=None):
        if con is None:
            with self.service.connect() as conn:
                return self.require_decision(actor,decision_id,action,subject_sha256,subject_revision,con=conn)
        row = self.validate_decision(con,decision_id,action,subject_sha256,actor)
        if subject_revision is not None and row['value'].get('subject_revision') != subject_revision:
            raise ApiError('owner_decision_inactive',403)
        return row

    def control(self, body, signature, raw_body, bearer=None):
        if is_d22_archive(self.host_binding.workspace_path):
            raise ApiError(RETIRED, 403)
        if (not isinstance(raw_body,bytes) or len(raw_body)>65536
                or not isinstance(signature,str) or not HEX.fullmatch(signature)
                or not hmac.compare_digest(signature, sign_control(self.host_binding,raw_body))):
            raise ApiError('owner_host_unauthenticated',401)
        try:
            if json.loads(raw_body) != body or not isinstance(body,dict): raise ValueError()
        except (ValueError,UnicodeError): raise ApiError('invalid_input',422) from None
        operation = body.get('operation')
        allowed = {'status':{'operation'},'materials':{'operation'},'receipt':{'operation','operation_id'},
            'challenge':{'operation','action','operation_id','payload'},
            'apply':{'operation','action','operation_id','payload','challenge_id','nonce','proof'}}
        if operation == 'standing_history':
            if self.standing is None: raise ApiError('standing_unconfigured',503)
            with self.service.connect() as con:
                actor = self._actor(bearer,con=con)
                return self.standing.history(con,actor,{k:v for k,v in body.items() if k!='operation'})
        if operation == 'standing_catalog':
            if self.standing is None: raise ApiError('standing_unconfigured',503)
            from .standing_catalog import catalog
            with self.service.connect() as con:
                actor = self._actor(bearer,con=con)
                return catalog(self, con, actor, body)
        if not isinstance(operation,str): raise ApiError('invalid_input',422)
        if operation not in allowed or set(body)!=allowed[operation]: raise ApiError('invalid_input',422)
        if operation == 'status': return self._status(bearer)
        if operation == 'materials':
            actor = self._actor(bearer)
            if self.business is None: raise ApiError('owner_business_unconfigured',503)
            return dict(self._status(bearer), **self.business.inspect(actor))
        try: operation_uuid = UUID(body['operation_id'])
        except (ValueError,TypeError,AttributeError): raise ApiError('invalid_input',422) from None
        if operation == 'receipt': return self._receipt(body['operation_id'],bearer)
        action = body['action']
        if not isinstance(action,str) or not isinstance(body['payload'],dict):
            raise ApiError('invalid_input',422)
        if not self.local_identity_enabled and action in {'enroll', 'reauth'}:
            raise ApiError('owner_local_identity_disabled', 403)
        standing_action = action in STANDING_ACTIONS
        if standing_action:
            if self.standing is None: raise ApiError('standing_unconfigured',503)
            if str(operation_uuid)!=body['operation_id']: raise ApiError('invalid_input',422)
        elif action not in ACTIONS: raise ApiError('invalid_input',422)
        if operation == 'challenge': return self._challenge(body,bearer)
        self._consume(body)
        if standing_action: return self._standing_apply(body,bearer)
        actor=None
        try:
            actor = None if body['action'] in {'enroll','reauth'} else self._actor(bearer,fresh=True)
            return self._apply(body,actor)
        except ApiError as exc:
            with self.service.connect(True) as con:
                self.service._audit(con,actor.employee_id if actor else 'owner-host',None,
                                    'owner_'+body['action'],exc.code)
                # These actions either validate purely or commit all work in one
                # management transaction, which has already rolled back on error.
                # Effect callbacks can have committed elsewhere and stay unknown.
                if body['action'] not in EFFECT_ACTIONS:
                    owner=self._owner(con)
                    if owner is not None:
                        employee_id=owner['value']['employee_id']
                        old=con.execute('SELECT 1 FROM commands WHERE actor=? AND operation_id=?',
                            (employee_id,body['operation_id'])).fetchone()
                        intent=con.execute("SELECT 1 FROM objects WHERE kind='owner_action_intent' AND natural_key=?",
                            (body['operation_id'],)).fetchone()
                        # A conflicting reuse of a pure action UUID cannot turn a
                        # prior uncertain effect into a terminal rejection.
                        if old is None and intent is None:
                            receipt=dict(state='rejected',operation_id=body['operation_id'],action=body['action'],
                                error={'code':exc.code},result={'outcome':'rejected','code':exc.code},owner_receipt_v1=True)
                            command_digest=fingerprint(dict(action=body['action'],payload=body['payload']))
                            con.execute('INSERT INTO commands VALUES(?,?,?,?)',(employee_id,
                                body['operation_id'],command_digest,json.dumps(receipt)))
            raise

    def _standing_apply(self,body,bearer):
        action,payload,key = body['action'],body['payload'],body['operation_id']
        command_digest = fingerprint(dict(action=action,payload=payload))
        with self.service.connect(True) as con:
            actor = self._actor(bearer,fresh=True,con=con)
            old = con.execute('SELECT * FROM commands WHERE actor=? AND operation_id=?',
                              (actor.employee_id,key)).fetchone()
            if old is not None:
                return self._record(con,actor.employee_id,key,command_digest,action,{})
            if con.execute("SELECT 1 FROM objects WHERE kind='owner_action_intent' AND natural_key=?",
                           (key,)).fetchone() is not None:
                raise ApiError('operation_conflict',409)
            con.execute('SAVEPOINT standing_action')
            try:
                result = self.standing.apply(con,actor,action,payload,key)
            except ApiError as exc:
                con.execute('ROLLBACK TO standing_action')
                failure = exc
                receipt = dict(state='rejected',operation_id=key,action=action,
                    error={'code':exc.code},result={'outcome':'rejected','code':exc.code},owner_receipt_v1=True)
                self.service._audit(con,actor.employee_id,None,'owner_'+action,exc.code,
                                    detail={'operation_id':key})
                con.execute('INSERT INTO commands VALUES(?,?,?,?)',
                            (actor.employee_id,key,command_digest,json.dumps(receipt)))
            else:
                return self._record(con,actor.employee_id,key,command_digest,action,result)
            finally:
                con.execute('RELEASE standing_action')
        raise failure

    def _status(self,bearer):
        with self.service.connect() as con:
            owner = self._owner(con)
            try: actor = self._actor(bearer,con=con)
            except ApiError: actor = None
            result = dict(owner=owner if actor else ({'enrolled':True} if owner else None),
                enrolled=owner is not None,authenticated=actor is not None,locked=actor is None,
                policy=None,decisions=[],subject=None,actions=sorted(ACTIONS),
                policy_document=dict(sha256=self.policy_document_sha256,code_sha256=self.code_sha256))
            if actor:
                if self.standing is not None:
                    result['actions'] = sorted(ACTIONS | STANDING_ACTIONS)
                session = con.execute('SELECT expires_at FROM sessions WHERE token_hash=?',(digest(bearer),)).fetchone()
                result.update(session_expires_at=session['expires_at'],fresh_auth_until=owner['value']['fresh_auth_until'])
                policy = con.execute("SELECT * FROM objects WHERE kind='owner_policy' AND natural_key='single_owner_governance.v1'").fetchone()
                result['policy'] = self.service._row(policy) if policy else None
                result['decisions'] = [self.service._row(r) for r in con.execute(
                    "SELECT * FROM objects WHERE kind='owner_decision' ORDER BY created_at DESC LIMIT 100")]
            return result

    def _challenge(self,body,bearer):
        if body['action'] not in {'enroll','reauth'}: self._actor(bearer,fresh=True)
        nonce = secrets.token_hex(32)
        value = dict(action=body['action'],operation_id=body['operation_id'],
            payload_sha256=fingerprint(body['payload']),nonce_hash=digest(nonce),used=False,
            expires_at=(self.clock()+timedelta(seconds=90)).isoformat())
        with self.service.connect(True) as con:
            count = con.execute("SELECT count(*) FROM objects WHERE kind='owner_challenge' AND json_extract(value,'$.used')=0 AND json_extract(value,'$.expires_at')>?",(self.clock().isoformat(),)).fetchone()[0]
            if count>=64: raise ApiError('owner_challenge_rate_limit',429)
            row = self.service._insert(con,'owner_challenge','owner-host',value)
        return dict(challenge_id=row['id'],nonce=nonce,operation_id=body['operation_id'],
                    action=body['action'],expires_at=value['expires_at'])

    def _consume(self,body):
        failure = None
        with self.service.connect(True) as con:
            try: row = self.service.get(body['challenge_id'],con=con)
            except ApiError: raise ApiError('owner_challenge_invalid',403) from None
            v = row['value']
            if row['kind']!='owner_challenge' or v.get('used'): raise ApiError('owner_challenge_invalid',403)
            self.service._update(con,row,dict(v,used=True))
            if (v['action']!=body['action'] or v['operation_id']!=body['operation_id']
                    or v['payload_sha256']!=fingerprint(body['payload'])
                    or not isinstance(body['nonce'],str) or not hmac.compare_digest(v['nonce_hash'],digest(body['nonce']))
                    or _date(v['expires_at'])<=self.clock()): failure='owner_challenge_invalid'
            proof = body['proof']
            if failure is None and (not isinstance(proof,dict) or set(proof)!={'sid_sha256','native_exe_sha256','credential_verified'}
                    or proof.get('sid_sha256')!=self.host_binding.sid_sha256
                    or proof.get('native_exe_sha256')!=self.host_binding.native_exe_sha256
                    or type(proof.get('credential_verified')) is not bool
                    or body['action'] in {'enroll','reauth'} and proof.get('credential_verified') is not True):
                failure='owner_windows_proof'
            if failure: self.service._audit(con,'owner-host',row['id'],'owner_challenge_apply',failure)
        if failure: raise ApiError(failure,403)

    def _receipt(self,key,bearer):
        cached=None;intent=None
        with self.service.connect() as con:
            owner=self._owner(con)
            if owner is None:raise ApiError('not_found',404)
            row=con.execute('SELECT result FROM commands WHERE actor=? AND operation_id=?',
                (owner['value']['employee_id'],key)).fetchone()
            if row is not None:
                stored=json.loads(row['result'])
                if stored.get('owner_receipt_v1') is not True:raise ApiError('not_found',404)
                if stored['action'] not in {'enroll','reauth'}:self._actor(bearer,con=con)
                cached={k:v for k,v in stored.items() if k!='owner_receipt_v1'}
                if stored['action']!='execute_worker':return cached
            actor=self._actor(bearer,con=con)
            found=con.execute("SELECT * FROM objects WHERE kind='owner_action_intent' AND natural_key=?",(key,)).fetchone()
            if found is not None:intent=self.service._row(found)
            elif cached is None:raise ApiError('not_found',404)
        if cached is not None:
            if intent is None:
                progress=dict(state='UNKNOWN',recovery_projection=True,reason='original_intent_missing')
            else:
                value=intent['value']
                if intent['owner']!=actor.employee_id:raise ApiError('forbidden',403)
                progress=self.business.recover(actor,'execute_worker',
                    dict(value['payload'],operation_id='owner-business-'+key),self.service.get(value['policy_id']))
            return dict(cached,state='completed' if progress.get('state')=='SETTLED' else 'unknown',
                result=progress,original_effect_result=cached['result'],recovered_read_only=True)
        return self._recover_intent(intent,actor)

    def _recover_intent(self,intent,actor):
        value=intent['value'];key=value['operation_id'];action=value['action']
        if intent['owner']!=actor.employee_id or action not in EFFECT_ACTIONS:
            raise ApiError('forbidden',403)
        result=None
        recover=getattr(self.business,'recover',None)
        if recover is not None:
            # Receipt reconciliation grants no new authority. Even a subsequently
            # revoked policy must permit readback of an already committed effect.
            policy=self.service.get(value['policy_id'])
            result=recover(actor,action,dict(value['payload'],operation_id='owner-business-'+key),policy)
        if result is None:
            return dict(state='unknown',operation_id=key,action=action,
                result={'outcome':'unknown','code':'owner_operation_unknown'})
        if not isinstance(result,dict): raise ApiError('owner_business_invalid_receipt',503)
        if result.get('recovery_projection') and result.get('state')!='SETTLED':
            return dict(state='unknown',operation_id=key,action=action,result=result,recovered=True)
        command_digest=fingerprint(dict(action=action,payload=value['payload']))
        with self.service.connect(True) as con:
            self._ensure_owner(con,actor)
            return self._record(con,actor.employee_id,key,command_digest,action,result,
                recovered=True,recovered_at=self.clock().isoformat())

    def _intent(self,actor,action,key,payload,policy):
        with self.service.connect(True) as con:
            current=self.require_policy(actor,con=con)
            if (current['id'],current['revision'])!=(policy['id'],policy['revision']):
                raise ApiError('revision_conflict',409)
            found=con.execute("SELECT * FROM objects WHERE kind='owner_action_intent' AND natural_key=?",(key,)).fetchone()
            if found is not None:
                existing=self.service._row(found)
                if (existing['owner']!=actor.employee_id or existing['value']['action']!=action
                        or existing['value']['payload_sha256']!=fingerprint(payload)):
                    raise ApiError('operation_conflict',409)
                return existing,False
            value=dict(action=action,operation_id=key,payload_sha256=fingerprint(payload),payload=payload,
                policy_id=policy['id'],policy_revision=policy['revision'])
            intent=self.service._insert(con,'owner_action_intent',actor.employee_id,value,key)
            self.service._audit(con,actor.employee_id,intent['id'],'owner_action_intent',detail={'operation_id':key,'action':action})
            return intent,True

    def _apply(self,body,actor):
        action=body['action'];payload=body['payload'];key=body['operation_id']
        command_digest=fingerprint(dict(action=action,payload=payload))
        intent=None
        with self.service.connect() as con:
            owner=self._owner(con)
            if owner:
                old=con.execute('SELECT * FROM commands WHERE actor=? AND operation_id=?',(owner['value']['employee_id'],key)).fetchone()
                if old:
                    if old['digest']!=command_digest: raise ApiError('operation_conflict',409)
                    receipt=json.loads(old['result'])
                    if receipt.get('owner_receipt_v1') is not True: raise ApiError('operation_conflict',409)
                    return {k:v for k,v in receipt.items() if k!='owner_receipt_v1'}
                found=con.execute("SELECT * FROM objects WHERE kind='owner_action_intent' AND natural_key=?",(key,)).fetchone()
                if found is not None: intent=self.service._row(found)
        if intent is not None:
            value=intent['value']
            if value['action']!=action or value['payload_sha256']!=fingerprint(payload):
                raise ApiError('operation_conflict',409)
            return self._recover_intent(intent,actor)
        if action in {'enroll','reauth'}: return self._session(action,payload,key,command_digest)
        # Collaborators validate immutable technical material before approval is committed.
        business_result=None;policy=None
        if action not in {'activate_policy','revoke'}:
            policy=self.require_policy(actor)
            if self.business is None: raise ApiError('owner_business_unconfigured',503)
            # Collaborator commands and the outer receipt share the original journal.
            # Give business effects their own deterministic key, preserving the native UUID.
            business_payload=dict(payload,operation_id='owner-business-'+key)
            if action in EFFECT_ACTIONS:
                intent,created=self._intent(actor,action,key,payload,policy)
                if not created: return self._recover_intent(intent,actor)
            if action=='migrate': business_result=self.business.migrate(actor,business_payload,policy)
            elif action in {'source_review','seal','worker_execution'}:
                business_result=self.business.decide(actor,action,business_payload,policy)
            else: business_result=self.business.execute(actor,action,business_payload,policy)
            if not isinstance(business_result,dict): raise ApiError('owner_business_invalid_receipt',503)
        with self.service.connect(True) as con:
            self._ensure_owner(con,actor)
            if action=='activate_policy':
                required={'document_sha256','reason','external_requirement','valid_until'}
                if not required<=set(payload) or set(payload)-required-{'revision'}:
                    raise ApiError('invalid_input',422)
                if payload['document_sha256']!=self.policy_document_sha256:
                    raise ApiError('owner_policy_document_changed',409)
                if payload['external_requirement']!='no_external_dual_identified':
                    raise ApiError('external_dual_review_required',403)
                until=_date(payload['valid_until'])
                if until<=self.clock() or until>self.clock()+timedelta(days=30) or not isinstance(payload['reason'],str) or not payload['reason'].strip():
                    raise ApiError('invalid_input',422)
                value=dict(version='single_owner_governance.v1',owner_employee_id=actor.employee_id,
                    document_sha256=self.policy_document_sha256,code_sha256=self.code_sha256,
                    external_requirement=payload['external_requirement'],valid_until=until.isoformat(),
                    reason=payload['reason'],revoked=False,emergency_stopped=False)
                verified=self._ensure_owner(con,actor)
                value['identity_verification']=dict(identity_id=verified['id'],revision=verified['revision'],
                    credential_verified_at=verified['value']['credential_verified_at'],
                    native_exe_sha256=verified['value']['native_exe_sha256'],
                    fresh_auth_until=verified['value']['fresh_auth_until'])
                old=con.execute("SELECT * FROM objects WHERE kind='owner_policy' AND natural_key='single_owner_governance.v1'").fetchone()
                if old is not None:
                    if 'revision' not in payload: raise ApiError('revision_required',428)
                    if payload['revision']!=str(old['revision']): raise ApiError('revision_conflict',409)
                result=self.service._update(con,self.service._row(old),value) if old else self.service._insert(con,'owner_policy',actor.employee_id,value,'single_owner_governance.v1')
            elif action=='revoke':
                if set(payload)-{'target_id','revision','reason','emergency_stopped'} or not {'target_id','revision','reason'}<=set(payload):
                    raise ApiError('invalid_input',422)
                target=self.service.get(payload['target_id'],con=con)
                if target['kind'] not in {'owner_policy','owner_decision'} or target['owner']!=actor.employee_id:
                    raise ApiError('forbidden',403)
                if target['revision']!=payload['revision']: raise ApiError('revision_conflict',409)
                if not isinstance(payload['reason'],str) or not payload['reason'].strip(): raise ApiError('invalid_input',422)
                result=self.service._update(con,target,dict(target['value'],revoked=True,
                    emergency_stopped=payload.get('emergency_stopped',False),revocation_reason=payload['reason']))
            else:
                current=self.require_policy(actor,con=con)
                if (current['id'],current['revision'])!=(policy['id'],policy['revision']): raise ApiError('revision_conflict',409)
                if action in {'source_review','seal','worker_execution'}:
                    subject=payload.get('subject_sha256') or business_result.get('subject_sha256')
                    revision=payload.get('subject_revision',business_result.get('subject_revision'))
                    if not isinstance(subject,str) or not HEX.fullmatch(subject) or not isinstance(revision,str):
                        raise ApiError('owner_subject_required',422)
                    until=_date(payload.get('valid_until',current['value']['valid_until']))
                    if until<=self.clock() or until>_date(current['value']['valid_until']): raise ApiError('invalid_input',422)
                    result=self.service._insert(con,'owner_decision',actor.employee_id,dict(
                        policy_id=current['id'],policy_revision=current['revision'],owner_employee_id=actor.employee_id,
                        action=action,subject_sha256=subject,subject_revision=revision,valid_until=until.isoformat(),
                        revoked=False,business_result=business_result),key)
                else: result=business_result
            return self._record(con,actor.employee_id,key,command_digest,action,result)

    def _session(self,action,payload,key,command_digest):
        if set(payload)-{'display_name'}: raise ApiError('invalid_input',422)
        with self.service.connect(True) as con:
            owner=self._owner(con)
            if owner is not None:
                old=con.execute('SELECT * FROM commands WHERE actor=? AND operation_id=?',
                    (owner['value']['employee_id'],key)).fetchone()
                if old is not None:
                    if old['digest']!=command_digest: raise ApiError('operation_conflict',409)
                    receipt=json.loads(old['result'])
                    if receipt.get('owner_receipt_v1') is not True: raise ApiError('operation_conflict',409)
                    return {k:v for k,v in receipt.items() if k!='owner_receipt_v1'}
            if action=='enroll':
                if owner is not None: raise ApiError('owner_already_enrolled',409)
                display=payload.get('display_name','Windows Owner')
                if not isinstance(display,str) or not 1<=len(display)<=100: raise ApiError('invalid_input',422)
                employee=self.service._insert(con,'employee','owner-host',dict(
                    issuer=ISSUER,subject=self.host_binding.sid_sha256,display_name=display,role='admin',
                    countries=['SG'],enabled=True,preferences={}),fingerprint(dict(issuer=ISSUER,subject=self.host_binding.sid_sha256)))
                owner=self.service._insert(con,'owner_identity',employee['id'],dict(employee_id=employee['id'],
                    sid_sha256=self.host_binding.sid_sha256,revoked=False,fresh_auth_until=self.clock().isoformat()),'windows-owner-v1')
            elif owner is None: raise ApiError('owner_not_enrolled',403)
            employee=self.service.get(owner['value']['employee_id'],con=con)
            actor=Principal(employee_id=employee['id'],role='admin',countries=employee['value']['countries'])
            self._ensure_owner(con,actor)
            fresh=(self.clock()+timedelta(minutes=5)).isoformat()
            owner=self.service._update(con,owner,dict(owner['value'],fresh_auth_until=fresh,
                credential_verified_at=self.clock().isoformat(),native_exe_sha256=self.host_binding.native_exe_sha256))
            expires=(self.clock()+timedelta(hours=1)).isoformat()
            claim=dict(operation_id=key,sid_sha256=self.host_binding.sid_sha256,expires_at=expires,employee_id=employee['id'])
            message='owner-session\n'+key+'|'+self.host_binding.sid_sha256+'|'+expires
            token=hmac.new(self.host_binding.key,message.encode(),hashlib.sha256).hexdigest()
            con.execute('UPDATE sessions SET revoked=1 WHERE employee_id=?',(employee['id'],))
            con.execute('INSERT INTO sessions VALUES(?,?,?,0)',(digest(token),employee['id'],expires))
            return self._record(con,employee['id'],key,command_digest,action,owner,session_claim=claim)

    def _record(self,con,actor,key,command_digest,action,result,**extra):
        old=con.execute('SELECT * FROM commands WHERE actor=? AND operation_id=?',(actor,key)).fetchone()
        if old is not None:
            if old['digest']!=command_digest: raise ApiError('operation_conflict',409)
            prior=json.loads(old['result'])
            if prior.get('owner_receipt_v1') is not True: raise ApiError('operation_conflict',409)
            return {k:v for k,v in prior.items() if k!='owner_receipt_v1'}
        receipt=dict(state='completed',operation_id=key,action=action,result=result,**extra)
        audit_action='owner_receipt_recovered' if extra.get('recovered') else 'owner_'+action
        self.service._audit(con,actor,result.get('id'),audit_action,detail={'operation_id':key,'action':action})
        con.execute('INSERT INTO commands VALUES(?,?,?,?)',(actor,key,command_digest,
            json.dumps(dict(receipt,owner_receipt_v1=True))))
        return receipt
