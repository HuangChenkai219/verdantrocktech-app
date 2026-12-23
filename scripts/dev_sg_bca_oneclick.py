"""Owner-only manual collection. All network, retention and admission stay in the BCA services."""
from dataclasses import dataclass, field
from threading import Condition, Thread
from uuid import UUID

from fastapi import Depends, Request
from verdantrock_leads.worker.autonomy_contracts import EmergencyBody
from verdantrock_leads.api.auth import ApiError
from verdantrock_leads.cleaning import normalize_match_text
from verdantrock_leads.lead_collection import sg_bca_leads as leads
from verdantrock_leads.worker.contracts import WorkerError


@dataclass
class Selection:
    new: set = field(default_factory=set)
    enrich: set = field(default_factory=set)
    existing: set = field(default_factory=set)
    missing: dict = field(default_factory=dict)
    pending: set = field(default_factory=set)

    @property
    def eligible(self):
        return self.new | self.enrich

    def result(self, requests):
        return dict(added=len(self.new), enriched=len(self.enrich), existing=len(self.existing),
                    pending=len(self.pending), requests=requests)


def classify(records, formal, candidates, names):
    result = Selection()
    for key, observations in leads.grouped(records).items():
        if key in formal:
            result.existing.add(key)
            continue
        labels = {normalize_match_text(r.name) for r in observations}
        if (len(labels) != 1 or key not in candidates and labels & names
                or not any(r.address and r.phones for r in observations)):
            result.pending.add(key)
        elif key in candidates:
            missing = {'name', 'address', 'company_type', 'business_contact'} - candidates[key]
            if missing:
                result.enrich.add(key)
                result.missing[key] = missing
            else:
                result.pending.add(key)
        else:
            result.new.add(key)
    return result


def process(records, formal, candidates, names, progress, admit, requests):
    selected = classify(records, formal, candidates, names)
    progress('admitting',len(records))
    if selected.eligible:
        receipt = admit(selected)
        if (receipt.get('state') != 'committed' or receipt.get('replay')
                or receipt['admitted'] != len(selected.eligible)):
            raise WorkerError('revision_conflict')
    return selected.result(requests)


class _Stopped(Exception):
    pass


class Task:
    """Coalesce overlapping clicks. Durable page and admission keys live in the underlying services."""
    def __init__(self, run, *, synthetic=False):
        self.run = run
        self.lock = Condition()
        self.controls = {}
        self.thread = None
        self.worker = None
        self.on_finish = None
        self.history = {}
        self.value = dict(operation_id=None, state='idle', rows=0, result=None, error=None, synthetic=synthetic)

    def status(self):
        with self.lock:
            return self.value.copy()

    def start(self, key, *, runner=None, source=None):
        with self.lock:
            if key in self.history:
                return self.history[key].copy()
            if self.worker and self.worker.emergency_state()['stopped']:
                raise ApiError('emergency_stopped',409)
            if self.thread and self.thread.is_alive():
                return self.value.copy()
            self.value.update(operation_id=key, state='reading', rows=0, error=None, result=None)
            self.thread = Thread(target=self._execute,args=(runner or self.run,source),name='bca-oneclick',daemon=True)
            self.thread.start()
            return self.value.copy()

    def stop_for_emergency(self):
        with self.lock:
            if self.thread and self.thread.is_alive() and self.value['state'] not in ('admitting','completed','blocked','stopped'):
                self.value['state']='stopping'
                self.lock.notify_all()

    def control(self, key, action, delivery=None):
        with self.lock:
            if delivery in self.controls:
                previous, result = self.controls[delivery]
                if previous != (key,action):
                    raise ApiError('operation_conflict',409)
                return result.copy()
            state = self.value['state']
            if key != self.value['operation_id'] or not self.thread or not self.thread.is_alive():
                raise ApiError('revision_conflict',409)
            if action=='pause' and state in ('reading','collecting','matching'):
                self.value['state']='pausing'
            elif action=='resume' and state=='paused':
                self.value['state']=self.stage
            elif action=='stop' and state in ('reading','collecting','matching','pausing','paused'):
                self.value['state']='stopping'
            else:
                raise ApiError('revision_conflict',409)
            if delivery:
                self.controls[delivery]=((key,action),self.value.copy())
            self.lock.notify_all()
            return self.value.copy()

    def _progress(self, state, rows):
        with self.lock:
            if self.value['state']=='pausing':
                self.stage=state
                self.value.update(state='paused',rows=rows)
                self.lock.wait_for(lambda:self.value['state']!='paused')
            if self.value['state']=='stopping' or (self.worker and self.worker.emergency_state()['stopped']):
                raise _Stopped
            self.value.update(state=state, rows=rows)

    def _execute(self, runner, source=None):
        try:
            result = runner(self._progress)
            outcome = dict(state='completed', result=result)
        except _Stopped:
            outcome = dict(state='stopped')
        except Exception as error:
            # No raw business data, native exception text or secrets in UI diagnostics.
            code = error.code if isinstance(error, (ApiError, WorkerError)) else 'handler_failed'
            outcome = dict(state='blocked', error=code)
        with self.lock:
            self.value.update(outcome)
            self.history[self.value['operation_id']] = self.value.copy()
        if self.on_finish is not None:
            try:
                self.on_finish(self.status(),source)
            except Exception:
                # A failed history append must never change the business result or retry a collection.
                with self.lock:
                    self.value['history_unavailable']=True
                    self.history[self.value['operation_id']]=self.value.copy()


def install_emergency(app, task, control, require, respond, *, verify_owner=None):
    """Expose the existing audited Worker gate without mounting other draft control routes."""
    import re
    admin = Depends(require('administration'))
    task.worker = control.worker

    @app.get('/v1/collection-control/emergency')
    def gate(actor=admin):
        return respond(control.emergency_status(actor,verify_owner=verify_owner))

    @app.post('/v1/collection-control/emergency')
    def change(request: Request, body: EmergencyBody, actor=admin):
        key=request.headers.get('idempotency-key','')
        revision=request.headers.get('if-match','')
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,100}',key) or not re.fullmatch(r'"[0-9]{1,18}"',revision):
            raise ApiError('precondition_required',428)
        if body.provider!='*' or len(body.reason.strip()) < 3:
            raise ApiError('invalid_input',422)
        receipt=control.emergency(actor,key,body,revision[1:-1],verify_owner=verify_owner)
        if body.stopped and control.worker.emergency_state()['stopped']:
            task.stop_for_emergency()
        return respond(receipt)


def install(app, task, authorize, respond, *, operations=None):
    @app.get('/v1/bca-collection')
    def status(request: Request):
        authorize(request)
        return respond(task.status())

    @app.post('/v1/bca-collection')
    async def start(request: Request):
        authorize(request)
        key = request.headers.get('idempotency-key','')
        try:
            body = await request.json()
            if str(UUID(key)) != key or not isinstance(body,dict):
                raise ValueError
            if set(body)=={'target','action'} and body['action'] in ('pause','resume','stop'):
                if str(UUID(body['target']))!=body['target']:
                    raise ValueError
                return respond(task.control(body['target'],body['action'],key))
            if body:
                if operations is None:
                    raise ValueError
                return respond(operations.command(task,key,body))
        except (ValueError, TypeError, AttributeError):
            raise ApiError('invalid_input',422) from None
        return respond(task.start(key))

    if operations:
        @app.get('/v1/bca-collection/summary')
        def summary(request:Request):
            authorize(request)
            return respond(operations.summary())


def run_local(directory, connection, update, *, settings=None):
    import d4_workspaces as workspaces
    from dev_sg_bca_scale import run
    with workspaces.file_lock(directory/'dev-standing-review.lock'):
        return run(directory, connection, update, settings=settings)
