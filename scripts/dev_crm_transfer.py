"""Review a specific directory projection, separately from collection and manual CRM rights."""
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from uuid import uuid4
import sqlite3
from urllib.parse import urlparse

import dev_crm_access as access
from verdantrock_leads.lead_collection.contracts import fingerprint
from verdantrock_leads.worker.contracts import WorkerError

KIND='crm_regional_destination_v1'
ACTION='crm_regional_destination_review'
FIELDS={'name':'name','address':'address','industry':'company_type','website':'website'}
ID_FIELD={'cn':'uscc','vn':'tax_id'}


def evidence(key,row):
    return fingerprint(dict(lead=key,record=row))


def admission(db,actor,key):
    cc,identity=key.split(':',1)
    source=db.execute("SELECT id,revision,value FROM objects WHERE kind=? AND owner=? AND natural_key=?",
                      ('formal_lead_admission_'+cc,actor,identity)).fetchone()
    if not source:return None
    # Binds original grants, revisions, overlays, evidence and retention dates without copying them.
    return fingerprint(list(source))


def permitted(owner,employee,key,row):
    """A grant is specific to the reviewed projection. All underlying lookups must still pass."""
    with owner.service.connect() as db:
        if owner._current(db)!=employee:
            return {}
        doc,actor=access._latest(db,SimpleNamespace(management=owner.service),KIND+'_'+key,ACTION)
        if not doc or not doc.get('admission') or doc['admission']!=admission(db,employee['id'],key):
            return {}
    if (not doc or actor!=employee['id'] or doc.get('revoked') is not False or
            doc.get('binding')!=access._intent(owner,employee,'',False)['binding'] or
            doc.get('lead')!=key or not doc.get('authority_reference') or
            datetime.fromisoformat(doc['until'])<=datetime.now(timezone.utc)):
        return {}
    return doc


def visible(key,listing):
    cc,identity=key.split(':',1)
    rows=listing(cc,only_ids={identity}).get(cc,[])
    matches=[r for r in rows if r.get('enterprise_id')==identity and r.get('country_code')==cc.upper()]
    if len(matches)>1:raise ValueError('identity_conflict')
    return matches[0] if matches else None


def check_independent(key,listing,extra):
    # Compare on the source side, never send restricted fields or matching fragments to CRM.
    from verdantrock_crm.daily import canonical
    row=visible(key,listing)
    if not row:raise ValueError('source_ineligible')
    values=[row.get(col) for col in ('name','address','uscc','tax_id','phone','email','website')]
    values.extend(row.get('phones') or [])
    values.extend(row.get('sites') or [])
    for fact in values:
        text=canonical(fact) if isinstance(fact,str) else ''
        if text and any(text==canonical(v) or len(text)>=6 and text in canonical(v) for v in extra.values()):
            raise ValueError('source_fields_denied')


def project(key,actor,listing,review,*,purpose='crm',require_crm=True):
    cc=key.split(':',1)[0]
    country=cc.upper()
    if cc not in {'cn','vn','my'} or actor.role!='admin' or country not in actor.countries:
        raise ValueError('scope_forbidden')
    def blocked(reason):
        return dict(country_code=country,eligible=False,blocked_reason=reason,prefills={})
    if purpose!='crm':return blocked('source_fields_denied')
    try:
        row=visible(key,listing)
        if not row:return blocked('source_not_available')
        grant=review(key,row)
        if not grant or grant.get('evidence')!=evidence(key,row):
            return blocked('crm_destination_rights_required')
        cols=dict(FIELDS,registration_id=ID_FIELD.get(cc,''))
        prefills={k:row[col].strip() for k,col in cols.items()
                  if col and k in grant['fields'] and isinstance(row.get(col),str) and row[col].strip()}
        if 'registration_id' in prefills:
            from verdantrock_leads.lead_collection.cn_identity import credit_code
            from verdantrock_leads.lead_collection.vn_yellow import tax_number
            valid=credit_code if cc=='cn' else tax_number
            number=valid(prefills.pop('registration_id'))
            if number:prefills['registration_id']=number
        if not prefills.get('name'):return blocked('source_fields_denied')
        # Preview only. Never persist source URLs or the attribution of a denied field.
        origins=row.get('field_sources') or {}
        basis={}
        for field in prefills:
            origin=origins.get(cols[field])
            if not origin and len(row.get('sources') or [])<=1:
                origin=row.get('source')
            host=urlparse(origin).hostname if isinstance(origin,str) else None
            basis[field]=host or '已核准的组合证据'
        return dict(country_code=country,eligible=True,enterprise_id=key,reference_only=True,
                    directory_visible=True,prefills=prefills,field_basis=basis,
                    provenance=dict(lead_id=key,review=grant['revision'],evidence=grant['evidence'],
                                    admission=grant.get('admission')))
    except (WorkerError,access.workspaces.WorkspaceError,KeyError,TypeError,sqlite3.Error,OSError) as error:
        raise ValueError('source_projection_unavailable') from error


def decide(owner,connection,listing,key,*,fields,authority_reference,until,revoke=False):
    """Owner-only local action. No HTTP write or implicit approval from selecting a country.

    The external authority reference must cover the complete source combination for
    the specified fields. Never use this to override an external restriction.
    """
    from verdantrock_crm.models import LeadLinkPreview
    key=str(LeadLinkPreview(lead_id=key).lead_id)
    cc=key.split(':')[0]
    if cc not in {'cn','vn','my'}:raise ValueError('scope_forbidden')
    employee=owner.require_existing(connection)
    if not revoke:
        fields=sorted(set(fields))
        if (cc.upper() not in access.countries(owner,employee) or 'name' not in fields or
                set(fields)-set(FIELDS)-({'registration_id'} if cc in ID_FIELD else set()) or
                not authority_reference.strip() or not datetime.now(timezone.utc)<until<=datetime.now(timezone.utc)+timedelta(days=30)):
            raise ValueError('authorization_scope')
    row=visible(key,listing) if not revoke else None
    if not revoke and not row:raise ValueError('source_not_available')
    with owner.service.connect() as db:
        original=admission(db,employee['id'],key)
    if not revoke and not original:raise ValueError('source_not_available')
    op=str(uuid4())
    binding=access._intent(owner,employee,'',False)['binding']
    doc=dict(revision=op,lead=key,admission=original,binding=binding,revoked=revoke,fields=[] if revoke else fields,
             authority_reference='' if revoke else authority_reference,
             until=None if revoke else until.isoformat(),evidence=None if revoke else evidence(key,row))
    msg=('撤销指定企业客户引用权限？'+key if revoke else
        f"仅此企业 {row['name']}（{cc.upper()}）。已核实单独许可涵盖所有相关来源及指定字段？\n"
        f"依据 {authority_reference}，字段 {', '.join(fields)}，截止 {until.isoformat()}。\n"
        "仅允许本人确认后关联和按原权限动态显示，原资料到期立即停止显示。禁止营销、导出和复制来源原文。")
    verified,actor,_=access.review(owner.directory,connection,msg,title='客户管理 · 单家来源用途复核')
    with verified.service.connect() as db:
        if not revoke and original!=admission(db,actor['id'],key):raise ValueError('revision_conflict')
    if (actor!=employee or binding!=access._intent(verified,actor,'',False)['binding'] or
            not revoke and visible(key,listing)!=row):
        raise ValueError('authorization_scope')
    writer=SimpleNamespace(service=access.write_service(verified),_current=verified._current,_reusable=verified._reusable)
    access.retry_busy(lambda:access.sign(writer,actor,connection,KIND+'_'+key,ACTION,op,doc))
    return op
