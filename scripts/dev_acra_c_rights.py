"""One native Owner review for local ACRA C rights. No execution authority."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
import sqlite3
import sys
from pathlib import Path
from string import ascii_uppercase
from uuid import UUID, uuid4

import d4_workspaces as workspaces
from dev_acra_c_review import actual_stores, inspect, read_db, rights_status
from dev_acra_c_environment import assess_region
from dev_acra_c_readiness import idle_or_safe_start
from dev_local_owner import DevLocalOwner
from verdantrock_leads.api.auth import ApiError, Principal
from verdantrock_leads.b2b_sources.acra.content_screening import POLICY_REVISION
from verdantrock_leads.b2b_sources.acra.filtered_transport import DATASET_ID, download_body
from verdantrock_leads.b2b_sources.acra.rights_revisions import EVIDENCE, RetentionTerms, ReviewTerms, RightsError, RightsRegistry
from verdantrock_leads.b2b_sources.acra.observed_stores import ObservedStoreSeal, describe
from verdantrock_leads.worker.acra_pilot import LIMITS, LIVE_ACRA_C_ENABLED
from verdantrock_leads.worker.acra_quota import AcraCQuota, INTERVAL_SECONDS, WINDOWS
from verdantrock_leads.worker.observed_live import COMMAND, GRANT_KIND, PREFIX, ObservedLiveApproval, unfinished_execution
from verdantrock_leads.worker.observed_live import preview as directed_execution_preview
from verdantrock_leads.worker.contracts import TaskSpec
from windows_dev import ROOT, LaunchError, check_artifact, local_workspace, validate_local


def review_preview(binding, terms=None):
    return dict(state='pending_owner', reviewed=False, execution_authorized=False, dataset_id=DATASET_ID,
        country='SG', shard='C', **download_body(live_company_only=True), binding=binding,
        licence_version='Singapore Open Data Licence 1.0', evidence=EVIDENCE,
        purposes=['internal_research','lead_discovery','human_review'], screening_policy=POLICY_REVISION,
        terms=terms.model_dump(mode='json') if terms else None, proposed_review_days=90,
        proposed_retention=RetentionTerms().model_dump(),
        attribution='ACRA / data.gov.sg, dataset name, acquisition date, current licence link',
        content_backup='disabled', cloud_sync=False, remote_processing=False,
        official_inquiry_sent=False, live_acra_enabled=LIVE_ACRA_C_ENABLED, scheduler=False,
        master_data=False, crm=False, export=False)


def native_confirm(preview, revision_id=None, *, dialog):
    if revision_id:
        message=f'撤销 ACRA C 数据使用权修订 {revision_id}？\n撤销后内容访问立即受阻，保留原审计及独立清理流程。'
    else:
        if not preview['terms']:
            return False
        terms=preview['terms']
        message=(f"来源：ACRA / data.gov.sg · C 分片 · {preview['licence_version']}\n"
                 f"Dataset {DATASET_ID} · Primary SSIC 23951 · Local Company · Live Company\n\n"
                 '固定字段：'+'、'.join(preview['columnNames'])+'\n\n'
                 '用途：公司内部商业线索发现、人工复核和内部研究。显示 ACRA、数据集、取得日期及许可。\n'
                 f"物理处理与存储国家：{terms['processing_country']}。仅此 DEV_LOCAL 本机，未配置内容备份、云同步或外部处理。\n"
                 '建议上限受更早期限约束：原 Metadata 30 日、投影原 CSV 72 小时、候选和复核理由 30 日、最小对账审计 365 日。\n'
                 '审阅有效期最多 90 日。来源或用途变化可立即追加撤销。\n'
                 f'筛查 {POLICY_REVISION}：先校验固定字段、个人识别信息及描述异常，明确越界和存疑的整批不得留存。\n'
                 '审批仅绑定已验证的候选和协议库。CRM、导出、对外分发和真实执行保持关闭。\n\n'
                 '是否确认以上事实，并批准这一版数据使用权？')
    return dialog(None,message,'ACRA C · 数据使用权',0x124)==6


def require_local_target(binding):
    assessment = assess_region()
    if (assessment['workspace_id'] != binding['workspace_id'] or assessment['drive_type'] != 'fixed'
            or assessment['sync_root_overlaps']):
        raise RightsError('acra_review_local_storage_unverified')


def pilot_preflight(directory, stores):
    registry = stores['rights_registry']
    rights = rights_status(directory, registry)
    quota = AcraCQuota()
    now = datetime.now(timezone.utc)
    with read_db(directory/'worker.sqlite3') as connection:
        count, reset = quota.day_usage(connection, now)
        pending = unfinished_execution(connection)
        last = connection.execute("""SELECT id,status,error_code FROM worker_runs
            WHERE substr(authorization_id,1,?)=? ORDER BY created_at DESC LIMIT 1""",
            (len(PREFIX),PREFIX)).fetchone()
    blockers = []
    draft = None
    if not rights['current_revision']:
        blockers.append('current_rights_and_retention_pending_owner_review')
    else:
        try:
            draft = directed_execution_preview(registry,now)
        except RightsError as error:
            blockers.append(str(error))
    if quota.daily_attempts-count < 6:
        blockers.append('internal_utc_budget_insufficient_for_worst_case')
    if pending:
        blockers.append('acra_c_previous_observed_execution_unsettled')
    return dict(status='BLOCKED' if blockers else 'AWAITING_EXECUTION_APPROVAL',checked_at=now.isoformat(),
                read_only=True,scope=review_preview(registry.binding),
                session_verified=True,rights=rights,budget=LIMITS,request_spacing_seconds=INTERVAL_SECONDS,draft=draft,
                local_rolling_windows=WINDOWS,local_utc_day=dict(reserved_attempts=count,
                    maximum=quota.daily_attempts,remaining=max(0,quota.daily_attempts-count),reset_at=reset.isoformat()),
                source_cross_endpoint_and_utc_daily_quota='UNKNOWN',
                sidecars={key:inspect(stores[key]) for key in ('candidate','protocol')},blockers=blockers,
                last_execution=dict(execution_id=last[0],status=last[1],error=last[2]) if last else None,
                safe_start='WORKER_DISABLED',scheduler=False,external_requests=0,execution_authorization_issued=False)


def confirm_execution(draft, *, dialog):
    return dialog(None,
        f"ACRA / data.gov.sg · {DATASET_ID}\n"
        f"执行 {draft['execution_id']}\n权利修订 {draft['rights_grant_revision']}\n"
        f"目标 {Path(draft['binding']['candidate']).name} · 中国 DEV_LOCAL 本机\n"
        'Primary SSIC 23951 · Local Company · Live Company\n'
        + '、'.join(draft['columnNames']) + '\n\n'
        '前后 Metadata 各一次，Initiate 一次，Poll 最多两次，CSV GET 一次。'
        '合计最多 5 次 API 和 1 次文件请求，起始间隔至少 13 秒，0 重试，0 费用。\n'
        '最多 20 条、2 MiB。异常、限流、权利变化或版本漂移即停止。'
        '内容仅用于隔离候选和人工复核，保留你已批准的期限。\n'
        '无企业主库或 CRM 写入，无 Scheduler 或全局 Recover。\n\n是否批准这一次真实采集？',
        'ACRA C · 单次真实执行',0x124)==6


def run_observed(directory, connection, stores, *, dialog):
    from verdantrock_leads.b2b_sources.acra.batch import BatchStore,load_batch_config
    from verdantrock_leads.b2b_sources.acra.config import load_acra
    from verdantrock_leads.b2b_sources.acra.rights_revisions import RightsRegistry
    from verdantrock_leads.storage import make_engine
    from verdantrock_leads.worker.acra_provider import ProviderRegistry
    from verdantrock_leads.worker.runtime import Worker
    from verdantrock_leads.worker.service import WorkerService

    with workspaces.file_lock(directory/'acra-c-pilot-readiness.lock'), idle_or_safe_start(directory,connection):
        owner=DevLocalOwner(directory)
        employee=owner.require_existing(connection)
        actor=Principal(employee_id=employee['id'],role='admin',countries=employee['value']['countries'])
        registry=RightsRegistry(owner.service,stores['rights_registry'].binding)
        preflight=pilot_preflight(directory,stores)
        if preflight['blockers']:
            raise RightsError(preflight['blockers'][0])
        require_local_target(registry.binding)
        draft=preflight['draft']
        operation=draft['operation_id']
        value=describe(stores['candidate'],stores['protocol'],registry.binding['candidate_authority'])
        seal=ObservedStoreSeal(registry.binding,value)
        payload=dict(draft=draft,store_seal=value,provisioned_hashes=stores['provisioned_hashes'])
        worker=WorkerService(directory/'worker.sqlite3')

        def verify_session(con,now):
            return owner._reusable(con,owner._current(con),connection,now)

        approval=ObservedLiveApproval(owner.service,employee['id'],operation,registry,verify_session)
        engine=make_engine('sqlite:///'+stores['candidate'].as_posix())
        try:
            worker.provider_registry=ProviderRegistry.for_acra_c_pilot(BatchStore(stores['protocol']),engine,
                load_acra(ROOT/'config'),load_batch_config(ROOT/'config'),approval)
            adapter=worker.provider_registry.adapter
            adapter.observed_store_seal=seal
            adapter.validate(TaskSpec.model_validate(draft['worker_spec']),worker.path)
            with worker.store.connect() as con:
                worker._emergency_gate(con,'sg_acra')
                if worker._governed(con):
                    raise RightsError('acra_observed_canonical_ledger_incompatible')
            if not confirm_execution(draft,dialog=dialog):
                return {'state':'cancelled'}
            require_local_target(registry.binding)
            current=actual_stores(directory,validate_local(directory))
            if current['rights_registry'].binding!=registry.binding:
                raise RightsError('acra_rights_target_mismatch')
            registry.require(draft['rights_grant_revision'])
            seal.validate()
            if pilot_preflight(directory,current)['blockers']:
                raise RightsError('acra_observed_preflight_changed')

            def approve(con,_):
                now=datetime.now(timezone.utc)
                if not verify_session(con,now):
                    raise RightsError('acra_live_owner_session')
                if now-datetime.fromisoformat(draft['reviewed_at'])>timedelta(minutes=5):
                    raise RightsError('acra_live_review_expired')
                value=dict(payload=payload,authorization_id=approval.grant_id,issued_at=now.isoformat(),
                           valid_until=(now+timedelta(minutes=10)).isoformat())
                row=owner.service._insert(con,GRANT_KIND,employee['id'],value,natural=operation)
                return dict(value,id=row['id'])

            owner._backup()
            owner.service._command(actor,operation,None,COMMAND,None,payload,approve,admin=True)
            execution=approval.stage(worker)
            ran=Worker(worker).run_once(execution_id=execution)
            state=worker.run(execution)
            status=worker.provider_status(execution)
            return dict(state=state['status'],execution_id=execution,operation_id=operation,
                        ran=ran,error=state['error_code'],budget=status)
        finally:
            engine.dispose()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    action=parser.add_mutually_exclusive_group()
    action.add_argument('--preflight',action='store_true')
    action.add_argument('--approve',action='store_true')
    action.add_argument('--execute-observed',action='store_true')
    action.add_argument('--identity-lookup',action='store_true')
    action.add_argument('--wide-measurement',choices=(*ascii_uppercase,'Others'))
    action.add_argument('--acra-wide-campaign',choices=('review','revoke','background-enable','background-disable'))
    action.add_argument('--collection-batch',choices=('start','pause','resume','stop'))
    action.add_argument('--acra-automation',choices=('approve','approve-sources','revoke','configure','manual','close-unresolved'))
    action.add_argument('--formal-destination',choices=('lead','lead-crm','revoke'))
    action.add_argument('--formal-profile-destination',choices=('lead','lead-crm','revoke'))
    action.add_argument('--sg-osm-review',choices=('status','import'))
    action.add_argument('--sg-overture-review',choices=('status','receive','reconcile','batch-status','batch-review','batch-revoke'))
    action.add_argument('--sg-website-review',choices=('status','collect','receipt','batch-status','batch-collect',
                                                         'admission-status','admission-review'))
    action.add_argument('--sg-bca-review',choices=('status','lookup','receipt'))
    action.add_argument('--windows-login-startup',choices=('enable','disable'))
    action.add_argument('--revoke',type=UUID,metavar='REVISION_ID')
    parser.add_argument('--collection-shard',choices=(*ascii_uppercase,'Others'),action='append')
    parser.add_argument('--collection-records',type=int,choices=range(1,21),default=20)
    parser.add_argument('--collection-code')
    parser.add_argument('--collection-side',choices=('primary','secondary'),default='primary')
    parser.add_argument('--collection-query',action='append')
    parser.add_argument('--collection-daily',type=int,choices=range(12,31),default=30)
    parser.add_argument('--batch-id',type=UUID)
    parser.add_argument('--batch-control-id',type=UUID)
    parser.add_argument('--automation-operation',type=UUID)
    parser.add_argument('--automation-execution',type=UUID)
    parser.add_argument('--website-enterprise',type=UUID)
    parser.add_argument('--website-admission',type=Path,metavar='LOCAL_PROPOSALS_JSON')
    parser.add_argument('--bca-target',choices=('accepted-local-lead','matched-local-candidate'))
    parser.add_argument('--bca-candidate',type=UUID)
    parser.add_argument('--auto-enabled',action='store_true')
    parser.add_argument('--auto-background',action='store_true')
    parser.add_argument('--joint-overture',action='store_true')
    parser.add_argument('--auto-time',action='append')
    parser.add_argument('--auto-slots',type=int,choices=range(1,5),default=1,
                        help='Maximum daily slots in a new standing grant')
    parser.add_argument('--auto-valid-days',type=int,choices=range(1,91),default=30)
    parser.add_argument('--auto-timezone',default='Asia/Shanghai')
    parser.add_argument('--auto-missed',choices=('skip','coalesce'),default='skip')
    parser.add_argument('--country',help='Actual physical processing and local storage country (ISO alpha-2)')
    parser.add_argument('--attest-local-only',action='store_true',help='No cloud sync, content backups or external processing')
    parser.add_argument('--desktop-parent',type=int,help=argparse.SUPPRESS)
    parser.add_argument('--profile-review-receipt-only', action='store_true', help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.approve and not (args.country and args.attest_local_only):
        parser.error('approval requires actual --country and --attest-local-only')
    if args.profile_review_receipt_only and not args.formal_profile_destination:
        parser.error('profile review action required')
    try:
        profile=check_artifact()
        directory=local_workspace(create=False)
        if args.desktop_parent is not None and (args.desktop_parent<=0 or
                Path(os.environ.get('VERDANTROCK_D13_CONFIG','')) != directory/'desktop-connection.json'):
            raise RightsError('acra_rights_desktop_workspace_mismatch')
        connection=validate_local(directory)
        stores=actual_stores(directory,connection)
        if stores is None or LIVE_ACRA_C_ENABLED:
            raise RightsError('acra_review_workspace_mismatch')
        registry=stores['rights_registry']
        terms=ReviewTerms(processing_country=args.country,storage_country=args.country,
                          local_only_attested=args.attest_local_only) if args.country else None
        preview=review_preview(registry.binding,terms)
        if args.preflight:
            print(json.dumps(pilot_preflight(directory,stores),ensure_ascii=False,indent=2))
            return 0
        if not (args.approve or args.revoke or args.execute_observed or args.identity_lookup or args.collection_batch or args.acra_automation
                or args.wide_measurement or args.acra_wide_campaign or args.formal_destination or args.formal_profile_destination
                or args.windows_login_startup or args.sg_osm_review or args.sg_overture_review or args.sg_website_review
                or args.sg_bca_review):
            print(json.dumps(preview,ensure_ascii=False,indent=2))
            return 0
        from ctypes import c_void_p, windll

        def dialog(_window,message,title,flags):
            return windll.user32.MessageBoxW(c_void_p(args.desktop_parent),message,title,flags)

        if (args.execute_observed or args.identity_lookup or args.collection_batch or args.acra_automation or args.formal_destination
                or args.formal_profile_destination
                or args.wide_measurement or args.acra_wide_campaign or args.windows_login_startup
                or args.sg_osm_review or args.sg_overture_review or args.sg_website_review or args.sg_bca_review):
            if args.desktop_parent is None or not windll.user32.IsWindow(c_void_p(args.desktop_parent)):
                raise RightsError('acra_rights_desktop_workspace_mismatch')
        if args.identity_lookup:
            from dev_acra_identity import native_identity
            from verdantrock_leads.worker.contracts import WorkerError

            try:
                raw=sys.stdin.buffer.read(4097)
                if not args.automation_operation or not 0<len(raw)<=4096:
                    raise WorkerError('authorization_scope')
                result=native_identity(directory,connection,args.automation_operation,json.loads(raw),dialog)
            except (WorkerError,ApiError) as error:
                result=dict(state='blocked',error=error.code)
            except (ValueError,OSError,sqlite3.Error):
                result=dict(state='blocked',error='acra_identity_lookup_unavailable')
            print(json.dumps(result,ensure_ascii=False))
            return 0
        if args.sg_osm_review:
            from dev_sg_osm_review import native_review

            try:
                result=native_review(directory,connection,args.sg_osm_review,args.automation_operation,dialog)
            except (ValueError,OSError,sqlite3.Error):
                result=dict(state='blocked',error='sg_osm_review_unavailable')
            print(json.dumps(result,ensure_ascii=False))
            return 0
        if args.acra_wide_campaign:
            from dev_acra_wide_review import native_wide_campaign_review,native_wide_campaign_revoke
            from verdantrock_leads.worker.contracts import WorkerError

            try:
                if args.automation_operation is None:
                    raise WorkerError('authorization_scope')
                if args.acra_wide_campaign.startswith('background-'):
                    from dev_acra_automation import native_wide_background

                    result=native_wide_background(directory,connection,args.automation_operation,
                                                  args.acra_wide_campaign=='background-enable',dialog)
                else:
                    command=native_wide_campaign_review if args.acra_wide_campaign=='review' else native_wide_campaign_revoke
                    result=command(directory,connection,args.automation_operation,dialog)
            except (WorkerError,ApiError) as error:
                result=dict(state='blocked',error=error.code)
            except (ValueError,OSError,sqlite3.Error):
                result=dict(state='blocked',error='acra_wide_campaign_unavailable')
            print(json.dumps(result,ensure_ascii=False))
            return 0
        if args.wide_measurement:
            from dev_acra_wide_review import native_wide_measurement
            from verdantrock_leads.worker.contracts import WorkerError

            try:
                if args.automation_operation is None:
                    raise WorkerError('authorization_scope')
                result = native_wide_measurement(directory, connection, args.automation_operation, args.wide_measurement, dialog)
            except (WorkerError,ApiError) as error:
                result = dict(state='blocked',error=error.code)
            except (ValueError,OSError,sqlite3.Error):
                result = dict(state='blocked',error='acra_wide_measurement_unavailable')
            print(json.dumps(result,ensure_ascii=False))
            return 0
        if args.sg_overture_review:
            from dev_sg_overture_review import native_review
            from verdantrock_leads.worker.contracts import WorkerError

            try:
                if args.sg_overture_review not in {'status','batch-status'} and args.automation_operation is None:
                    raise WorkerError('authorization_scope')
                result=native_review(directory,connection,args.sg_overture_review,args.automation_operation,dialog,registry.binding)
            except (WorkerError,ApiError) as error:
                result=dict(state='blocked',error=error.code)
            except (ValueError,OSError,sqlite3.Error):
                result=dict(state='blocked',error='sg_overture_review_unavailable')
            print(json.dumps(result,ensure_ascii=False))
            return 0
        if args.sg_website_review:
            from dev_sg_website_review import (load_website_admission, native_website,
                                               native_website_admission, native_website_batch)
            from verdantrock_leads.worker.contracts import WorkerError

            try:
                operation=str(args.automation_operation) if args.automation_operation else None
                if args.sg_website_review.startswith('admission-'):
                    if args.website_enterprise or args.website_admission is None:
                        raise WorkerError('authorization_scope')
                    result=native_website_admission(directory,connection,args.sg_website_review.removeprefix('admission-'),
                        load_website_admission(args.website_admission),dialog,operation=operation)
                elif args.sg_website_review.startswith('batch-'):
                    if args.website_enterprise or args.website_admission:
                        raise WorkerError('authorization_scope')
                    result=native_website_batch(directory,connection,args.sg_website_review.removeprefix('batch-'),
                                                dialog,operation=operation)
                else:
                    if args.website_admission or not args.website_enterprise or (args.sg_website_review != 'status' and not operation):
                        raise WorkerError('authorization_scope')
                    result=native_website(directory,connection,args.sg_website_review,str(args.website_enterprise),
                                          dialog,operation=operation)
            except (WorkerError,ApiError) as error:
                result=dict(state='blocked',error=error.code)
            except (ValueError,OSError,sqlite3.Error,workspaces.WorkspaceError):
                result=dict(state='blocked',error='sg_website_review_unavailable')
            print(json.dumps(result,ensure_ascii=False))
            return 0
        if args.sg_bca_review:
            from dev_sg_bca_review import native_bca_lookup,verify_parent_window
            from verdantrock_leads.worker.contracts import WorkerError

            try:
                if (not args.bca_target or (args.sg_bca_review!='status' and args.automation_operation is None)
                        or (args.bca_candidate is not None) != (args.bca_target=='matched-local-candidate')):
                    raise WorkerError('authorization_scope')
                verify_parent_window(directory,profile,args.desktop_parent)

                def reviewed_dialog(window,message,title,flags):
                    verify_parent_window(directory,profile,args.desktop_parent)
                    response=dialog(window,message,title,flags)
                    verify_parent_window(directory,profile,args.desktop_parent)
                    return response

                result=native_bca_lookup(directory,connection,args.sg_bca_review,None,reviewed_dialog,
                    operation=args.automation_operation,accepted_local_lead=args.bca_target=='accepted-local-lead',
                    candidate_id=args.bca_candidate)
            except (WorkerError,ApiError) as error:
                result=dict(state='blocked',error=error.code)
            except (ValueError,OSError,sqlite3.Error,workspaces.WorkspaceError,LaunchError):
                result=dict(state='blocked',error='sg_bca_review_unavailable')
            print(json.dumps(result,ensure_ascii=False))
            return 0
        if args.windows_login_startup:
            from dev_windows_login_startup import review_login_startup

            try:
                result=review_login_startup(directory,connection,args.windows_login_startup=='enable',dialog)
            except (OSError, ValueError) as error:
                result=dict(state='blocked',error=str(error) if isinstance(error,ValueError) else 'windows_login_startup_unavailable')
            print(json.dumps(result,ensure_ascii=False))
            return 0
        if args.formal_profile_destination:
            from dev_formal_lead_rights import native_profile_destination

            try:
                raw = sys.stdin.buffer.read(4097)
                if not args.automation_operation or not 0 < len(raw) <= 4096:
                    raise ApiError('destination_field_scope', 422)
                result = native_profile_destination(directory, connection, stores, str(args.automation_operation),
                    json.loads(raw), scope=args.formal_profile_destination, dialog=dialog,
                    receipt_only=args.profile_review_receipt_only)
            except ApiError as error:
                result = dict(state='blocked', error=error.code)
            except (ValueError, OSError, sqlite3.Error, workspaces.WorkspaceError, LaunchError, RightsError):
                result = dict(state='blocked', error='profile_destination_review_unavailable')
            print(json.dumps(result, ensure_ascii=False))
            return 0
        if args.formal_destination:
            from dev_formal_lead_rights import native_destination

            if args.automation_operation is None:
                parser.error('destination operation required')
            try:
                result=native_destination(directory,connection,stores,str(args.automation_operation),args.collection_shard or (),
                                          scope=args.formal_destination,dialog=dialog)
            except (ApiError,RightsError) as error:
                result=dict(state='blocked',error=error.code if isinstance(error,ApiError) else str(error))
            print(json.dumps(result,ensure_ascii=False))
            return 0
        if args.acra_automation:
            from dev_acra_automation import native_action
            from verdantrock_leads.worker.contracts import WorkerError

            if not args.automation_operation or (args.acra_automation=='close-unresolved' and
                                                  not (args.batch_id and args.automation_execution)):
                parser.error('automation operation or reconciliation identity required')
            try:
                result=native_action(directory,connection,args,dialog)
            except (WorkerError,ApiError) as error:
                result=dict(state='blocked',error=error.code)
            print(json.dumps(result,ensure_ascii=False))
            return 0
        if args.collection_batch:
            from dev_acra_collection import run_batch
            from verdantrock_leads.worker.contracts import WorkerError

            if args.collection_batch!='start' and not (args.batch_id and args.batch_control_id):
                parser.error('batch controls require a batch and operation ID')
            try:
                result=run_batch(directory,connection,args,dialog=dialog)
            except (WorkerError, ApiError) as error:
                result=dict(state='blocked',error=error.code)
            print(json.dumps(result,ensure_ascii=False))
            return 0
        if args.execute_observed:
            print(json.dumps(run_observed(directory,connection,stores,dialog=dialog),ensure_ascii=False))
            return 0

        # A modal opened by this local process is the only approving entry point.
        with workspaces.file_lock(directory/'acra-c-pilot-readiness.lock'):
            if args.approve:
                require_local_target(registry.binding)
            if not native_confirm(preview,str(args.revoke) if args.revoke else None,dialog=dialog):
                return 0
            current=validate_local(directory)
            refreshed=actual_stores(directory,current)['rights_registry']
            if refreshed.binding!=registry.binding:
                raise RightsError('acra_rights_target_mismatch')
            owner=DevLocalOwner(directory)
            employee=owner.require_existing(current)
            actor=Principal(employee_id=employee['id'],role='admin',countries=employee['value']['countries'])

            def verify(con):
                found=owner._current(con)
                return found if owner._reusable(con,found,current,datetime.now(timezone.utc)) else None

            # Back up Management consistently before the optional guard migration.
            if args.approve:
                require_local_target(registry.binding)
                owner._backup()
            registry=RightsRegistry(owner.service,registry.binding)
            key=str(uuid4())
            result=(registry.revoke(actor,key,str(args.revoke),verify_owner=verify) if args.revoke
                    else registry.approve(actor,key,terms,verify_owner=verify))
            print(json.dumps(result,ensure_ascii=False,indent=2))
            return 0
    except (ApiError,ValueError,OSError,workspaces.WorkspaceError) as error:
        parser.exit(2,f'ACRA C rights operation stopped: {getattr(error,"code",str(error))}\n')


if __name__=='__main__':
    raise SystemExit(main())
