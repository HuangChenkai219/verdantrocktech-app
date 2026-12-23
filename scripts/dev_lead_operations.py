"""Small DEV_LOCAL adapter over the existing Worker, source grants and formal services."""
from datetime import datetime, timezone
import json
from uuid import UUID
from fastapi import Depends, Query, Request
from verdantrock_leads.api.auth import ApiError, Principal
from verdantrock_leads.lead_collection.contracts import fingerprint
from verdantrock_leads.lead_collection import sg_multisource as multi
from verdantrock_leads.worker import sg_bca_leads as flow
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.worker.service import WorkerService
import d4_workspaces as workspaces

OPTIONS='sg_bca_task_options'
DEFAULT=dict(cache_only=False,workheads=list(flow.scale.CATEGORIES))


def public_plan(row):
    spec=row['spec']
    visible={k:spec[k] for k in ('provider','handler','schedule','scope','limits','timeout_seconds') if k in spec}
    return dict(plan_id=row['plan_id'],enabled=bool(row['enabled']),spec=visible,
                revision=str(row.get('revision',0)),next_run_at=row.get('next_run_at'),last_attempt_at=row.get('last_attempt_at'),
                last_success_at=row.get('last_success_at'))


def options(body):
    heads=body.get('workheads')
    if (type(body.get('cache_only')) is not bool or type(heads) is not list or not heads
            or not all(isinstance(h,str) and h in flow.scale.CATEGORIES for h in heads)
            or len(heads)!=len(set(heads))):
        raise ApiError('invalid_input',422)
    return dict(cache_only=body['cache_only'],workheads=[h for h in flow.scale.CATEGORIES if h in heads])


class LeadOperations:
    def __init__(self,owner,connection,verify):
        self.owner,self.connection,self.verify=owner,connection,verify
        self.worker=WorkerService(owner.directory/'worker.sqlite3')
        self.directories={}
        self.manual_tasks={}

    def _options(self,db):
        row=db.execute('SELECT * FROM objects WHERE kind=? ORDER BY rowid DESC LIMIT 1',(OPTIONS,)).fetchone()
        if not row:
            return dict(settings=DEFAULT,revision=fingerprint(DEFAULT))
        value=options(json.loads(row['value']))
        return dict(settings=value,revision=fingerprint(dict(id=row['id'],settings=value)))

    def settings(self):
        with self.owner.service.connect() as db:
            return self._options(db)

    def summary(self):
        now=self.worker.clock().astimezone(timezone.utc)
        day=now.date().isoformat()
        with self.worker.store.connect() as db:
            entries=db.execute("""SELECT u.provider,u.status,count(*) AS n,sum(u.cost_microusd) AS cost,
                sum(substr(u.created_at,1,10)=?) AS today FROM provider_usage u JOIN worker_runs r ON u.run_id=r.id
                WHERE json_extract(r.spec_json,'$.scope.country_code')='SG' GROUP BY u.provider,u.status
                ORDER BY u.provider,u.status""",(day,)).fetchall()
            pending=db.execute("""SELECT id, status, created_at, json_extract(spec_json,'$.provider') AS provider
                FROM worker_runs WHERE external_pending=1 AND json_extract(spec_json,'$.scope.country_code')='SG'
                ORDER BY rowid DESC LIMIT 100""").fetchall()
            snapshots=db.execute("""SELECT count(*) AS pages,coalesce(sum(json_extract(s.checkpoint_json,'$.rows')),0) AS n,
                min(json_extract(s.checkpoint_json,'$.expires')) AS earliest
                FROM worker_steps s JOIN worker_runs r ON r.id=s.run_id
                WHERE s.step_key=? AND json_extract(s.checkpoint_json,'$.expires')>?
                AND r.status IN ('completed','partial') AND json_extract(r.receipt_json,'$.synthetic')=0""",
                (flow.STEP,now.isoformat())).fetchone()
        grants={}
        for name,read in [('CR10B',flow.current),('scale',flow.current_scale),('query',flow.current_multi)]:
            try:
                scope=read(self.owner,self.worker)
                grants[name]=dict(state='active',until=scope['valid_until'],daily=scope['product_daily_requests'])
            except WorkerError as ex:
                grants[name]=dict(state=ex.code)
        from dev_collection_home import dashboard,last_admissions,map_permissions
        with self.worker.store.connect() as db:
            workspace=dashboard(db,day,self.directories,self.manual_tasks,include_sg=True)
        if self.directories:
            with self.owner.service.connect() as db:
                actor=self.verify(db)
                if not actor:
                    raise ApiError('owner_session_required',401)
                workspace['previous']=last_admissions(db,actor['id'],workspace['grants'])
            workspace['grants'].update(map_permissions(self.owner,self.connection,self.worker))
        return dict(**self.settings(),day=day,grants=grants,workspace=workspace,usage=[dict(x) for x in entries],
                    pending=[dict(x) for x in pending],snapshots=dict(snapshots))

    def command(self,task,key,body):
        if body.get('action')=='save' and set(body)=={'action','revision','cache_only','workheads'}:
            value=options(body)
            with self.owner.service.connect() as db:
                user=self.verify(db)
                if not user:
                    raise ApiError('owner_session_required',401)
            actor=Principal(employee_id=user['id'],role='admin',countries=user['value']['countries'])
            def save(db,_):
                current=self.verify(db)
                if not current or current['id']!=actor.employee_id:
                    raise ApiError('owner_session_required',401)
                if self._options(db)['revision']!=body['revision']:
                    raise ApiError('revision_conflict',409)
                row=self.owner.service._insert(db,OPTIONS,actor.employee_id,value,key)
                return dict(id=row['id'],**self._options(db))
            return self.owner.service._command(actor,key,None,'sg_bca_save_options',None,body,save,admin=True)
        if body.get('action')=='query' and set(body)=={'action','field','value','offset','limit','execute'}:
            if type(body['execute']) is not bool:
                raise ApiError('invalid_input',422)
            cursor=multi.query_key(body['field'],body['value'],body['offset'],body['limit'])
            plan=multi.plan(cursor)
            scope=flow.current_multi(self.owner,self.worker)
            slot,_=flow.cycle(scope,self.worker.clock())
            execution=flow.bca.lookup_execution_id(self.worker.authority_id,flow.operation(scope,slot,cursor))
            with self.worker.store.connect() as db:
                row=db.execute('SELECT status,external_pending FROM worker_runs WHERE id=?',(execution,)).fetchone()
                conflict=db.execute("""SELECT 1 FROM worker_runs WHERE external_pending=1
                        AND json_extract(spec_json,'$.provider')='sg_bca'""").fetchone()
            if not body['execute']:
                return dict(fields=plan['parameters']['fields'],limit=body['limit'],offset=body['offset'],
                            previous=row['status'] if row else None,blocked=bool(conflict and not row),
                            external_requests=0)
            if not row and conflict:
                raise ApiError('unsafe_resume',409)
            def run(update):
                from dev_sg_multisource import supplemental,normal
                from dev_acra_c_review import workspace_binding
                from dev_acra_c_rights import require_local_target
                with workspaces.file_lock(self.owner.directory/'dev-standing-review.lock'):
                    normal(self.connection)
                    require_local_target(workspace_binding(self.owner.directory,self.connection,background=True))
                    flow.dev.cache_directory(self.owner.directory,create=True)
                    update('collecting',0)
                    rows,_,report=supplemental(self.owner,self.worker,scope,progress=update,keys=[cursor])
                    if not report['pages'] or 'error' in report['pages'][0]:
                        raise WorkerError('response_format')
                    update('matching',len(rows))
                    return dict(added=0,enriched=0,existing=0,pending=len(rows),requests=report['requests'],
                                preview=True,cached=0 if report['requests'] else len(rows))
            return task.start(key,runner=run,source='query')
        raise ApiError('invalid_input',422)


def install_plan_reads(app,worker,require,ok):
    @app.get('/v1/worker/plans')
    def plans(request:Request,limit:int=Query(100,ge=1,le=100),offset:int=Query(0,ge=0,le=10000),
              actor=Depends(require('read'))):
        with worker.store.connect() as db:
            rows=db.execute("""SELECT id AS plan_id,enabled,revision,next_run_at,last_attempt_at,last_success_at,spec_json
                FROM worker_plans WHERE json_extract(spec_json,'$.scope.country_code') IN (SELECT value FROM json_each(?))
                ORDER BY rowid DESC LIMIT ? OFFSET ?""",(json.dumps(actor.countries),limit+1,offset)).fetchall()
        return ok(request,dict(items=[public_plan(dict(r,spec=json.loads(r['spec_json']))) for r in rows[:limit]],
            limit=limit,offset=offset,total=None,next_offset=offset+limit if len(rows)>limit else None,partial=len(rows)>limit))

    @app.get('/v1/worker/plans/{identity}')
    def detail(identity:UUID,request:Request,actor=Depends(require('read'))):
        try:
            row=worker.plan(str(identity))
        except WorkerError:
            raise ApiError('not_found',404) from None
        if row['spec']['scope']['country_code'] not in actor.countries:
            raise ApiError('scope_forbidden',403)
        return ok(request,public_plan(row))
