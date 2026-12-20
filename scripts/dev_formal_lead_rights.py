"""Trusted Windows Owner approval for exact, field-minimized SG business destinations."""
from datetime import datetime, timezone

from verdantrock_leads.api.auth import ApiError, Principal
from verdantrock_leads.b2b_sources.acra.collection_plan import load_catalog
from verdantrock_leads.b2b_sources.acra.rights_revisions import RightsError
from verdantrock_leads.lead_collection.contracts import stable_id
from verdantrock_leads.lead_collection.formal_leads import DestinationReview, FormalLeadService, ProfileDestinationReview

import d4_workspaces as workspaces
from dev_acra_c_review import actual_stores
from dev_local_owner import DevLocalOwner
from windows_dev import ROOT,validate_local

LICENCE='https://data.gov.sg/open-data-licence'
PROFILE_FIELDS = {'address': '公司地址', 'company_type': '实际业务类型', 'business_contact': '公开业务联系方式'}
ADDRESS_TYPES = {'registered_address': '注册地址', 'office_address': '办公地址',
                 'operating_place': '经营地址', 'production_facility': '工厂地址'}


def destination_catalog(registry, service):
    rows=[]
    for dataset in load_catalog(ROOT/'config').datasets:
        try:
            deadline=registry.for_dataset(dataset).require().review_expires_at if registry else None
        except RightsError:
            deadline=None
        with service.management.connect() as con:
            lead=bool(service._grants(con,[dataset.dataset_id],'lead'))
            crm=bool(service._grants(con,[dataset.dataset_id],'crm'))
        rows.append(dict(shard=dataset.shard,dataset_id=dataset.dataset_id,
                         source_scope_current=deadline is not None,lead=lead,crm=crm,
                         source_until=deadline.isoformat() if deadline else None))
    return dict(items=rows,licence_url=LICENCE,fields=['name','registration_id'])


def native_destination(directory,connection,stores,operation,shards,*,scope,dialog):
    from dev_acra_c_rights import require_local_target

    if scope not in {'lead','lead-crm','revoke'}:
        raise ApiError('destination_field_scope',422)
    registry=stores['rights_registry']
    require_local_target(registry.binding)
    resolved=[d for d in load_catalog(ROOT/'config').datasets if d.shard in shards]
    if not resolved or len(resolved)!=len(shards):
        raise ApiError('destination_dataset_scope',422)
    owner=DevLocalOwner(directory)
    employee=owner.require_existing(connection)
    actor=Principal(employee_id=employee['id'],role='admin',countries=employee['value']['countries'])
    names='、'.join(row.shard for row in resolved)
    if scope=='revoke':
        description=f'分片 {names}。撤销正式线索与客户库的用途许可，原始采集权及回执保持。'
    else:
        for row in resolved:
            registry.for_dataset(row).require()
        purpose='正式线索及负责人手动转入客户库' if scope=='lead-crm' else '正式线索'
        description=(f'分片 {names}。依据 Singapore Open Data Licence 1.0 审阅 {purpose}，仅限已核实的企业登记名称和 UEN。\n'
                     '处理与存储继续限于中国本机。原字段留存、来源权利与可用身份证据继续约束每次读取和写入。\n'
                     '不包括个人资料、地图地点内容、网站字段、出口营销或导出用途。')
    if dialog(None,description,'新加坡 · 业务去向权利',0x124)!=6:
        return dict(state='cancelled')
    with workspaces.file_lock(directory/'acra-c-pilot-readiness.lock'):
        current=validate_local(directory)
        bound=actual_stores(directory,current)
        if not bound or bound['rights_registry'].binding!=registry.binding:
            raise ApiError('destination_workspace_changed',409)
        registry=bound['rights_registry']
        owner.require_existing(current)

        def verify(con):
            existing=owner._current(con)
            return existing if owner._reusable(con,existing,current,datetime.now(timezone.utc)) else None

        service=FormalLeadService(owner.service,lambda _:None,verify_owner=verify)
        owner._backup()
        for row in resolved:
            expires=(registry.for_dataset(row).require().review_expires_at if scope!='revoke'
                     else datetime(2000,1,1,tzinfo=timezone.utc))
            review=DestinationReview(dataset_id=row.dataset_id,review_reference=f'{LICENCE} | SG-ACRA entity name and UEN',
                expires_at=expires,lead_fields=['name','registration_id'],
                crm_fields=['name','registration_id'] if scope=='lead-crm' else [])
            key=stable_id('formal-destination-batch',operation,row.dataset_id)
            service.review_destination(actor,key,review,revoke=scope=='revoke')
    return dict(state='revoked' if scope=='revoke' else 'approved')


def native_profile_destination(directory, connection, stores, operation, document, *, scope, dialog, receipt_only=False):
    from dev_acra_c_rights import require_local_target
    from dev_safe_start import create_safe_api

    if scope not in {'lead', 'lead-crm', 'revoke'} or not isinstance(document, dict) or 'crm' in document:
        raise ApiError('destination_field_scope', 422)
    review = ProfileDestinationReview.model_validate(dict(document, crm=scope=='lead-crm'))
    if review.review_reference != review.review_reference.strip() or not review.review_reference.isprintable():
        raise ApiError('destination_field_scope', 422)
    registry = stores['rights_registry']
    require_local_target(registry.binding)
    owner = DevLocalOwner(directory)
    original = owner.require_existing(connection)
    actor = Principal(employee_id=original['id'], role='admin', countries=original['value']['countries'])
    revoking = scope == 'revoke'
    state = 'revoked' if revoking else 'approved'

    with workspaces.file_lock(directory/'acra-c-pilot-readiness.lock'):
        current = validate_local(directory)
        bound = actual_stores(directory, current)
        if (not bound or bound['rights_registry'].binding != registry.binding
                or current.get('token') != connection.get('token')):
            raise ApiError('destination_workspace_changed', 409)
        service = create_safe_api(directory, current, candidate_stores=bound, operational=True).state.formal_leads
        receipt = service.profile_destination_receipt(actor, operation, review, revoke=revoking)
        if receipt:
            return dict(state=state, revision_id=receipt['id'], operation_id=operation)
        if receipt_only:
            return dict(state='not_found', operation_id=operation)
        name, field = service.profile_destination_confirmation(actor, review)
        def text(value):
            return ' '.join(''.join(character if character.isprintable() else ' ' for character in value).split())
        purpose = '撤销该字段正式线索与 CRM 用途' if revoking else (
            '正式线索与 CRM 内部保存' if review.crm else '正式线索内部使用')
        statement = (f'企业 {text(name)}\n字段 {PROFILE_FIELDS[field.field]} {ADDRESS_TYPES.get(field.address_type, "")}\n'
                     f'现有证据 {text(field.fact.value)}\n来源 {text(field.fact.source_url)}\n'
                     f'观察时间 {field.fact.observed_at.isoformat()}\n'
                     f'用途 {purpose}\n依据 {review.review_reference}\n截止 {review.expires_at.isoformat()}\n'
                     '请确认原始材料支持该字段和企业归属，且适用许可明确允许所选用途。'
                     '本次决定不发起采集、不转换 CRM、不允许导出。')
        if dialog(None, statement, '新加坡 · 企业字段用途复核', 0x124) != 6:
            return dict(state='cancelled')
        owner.require_existing(current)
        owner._backup()
        receipt = service.review_profile_destination(actor, operation, review, revoke=revoking)
        return dict(state=state, revision_id=receipt['id'], operation_id=operation)
