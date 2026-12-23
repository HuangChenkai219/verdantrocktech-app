"""Bounded manual provider trials. No batch, no storage of returned places or keys."""
import re
import time
from uuid import uuid4
from dev_map_trial_review import current
from dev_navigation import clean
from verdantrock_leads.lead_collection.contracts import fingerprint
from verdantrock_leads.multi_source.config import Limits
from verdantrock_leads.multi_source.usage import UsageLedger
from verdantrock_leads.worker.contracts import WorkerError

NAMES={'SG':'Singapore','VN':'Vietnam','MY':'Malaysia'}
PREFIX='map02_trial_'


def approved_address(scope,provider,row):
    cc=row['country'].upper()
    if cc not in scope['markets'].get(provider,[]):raise WorkerError('authorization_scope')
    if cc=='CN' and (row.get('province')!='广东省' or not row.get('city')):
        raise WorkerError('authorization_scope')
    value=clean(row['address'])
    if not 4<=len(value)<=225 or re.search(r'[\x00-\x1f]',value):
        raise WorkerError('authorization_scope')
    if cc=='CN':
        return value if row['city'] in value else row['city']+value
    return value if value.lower().endswith(NAMES[cc].lower()) else value+', '+NAMES[cc]


def reserve(service,provider,row,*,channel):
    """Only an attended single-company lookup on a currently authorized row."""
    scope=current(service.owner,service.worker)
    base,principal=service.authorize()
    if principal.employee_id!=scope['binding']['owner'] or channel not in ('public_form','free_api'):
        raise WorkerError('authorization_scope')
    query=approved_address(scope,provider,row)
    limits=Limits(max_requests_per_day=scope['per_provider_requests'],max_requests_per_run=1,
                  min_interval_seconds=scope['interval'],monthly_budget_usd=0)
    product=PREFIX+provider
    subject=fingerprint([scope['revision'],row['id']])
    def guard(db,source,run_id,intent,cost):
        service.worker._emergency_gate(db,source)
        entries=db.execute('SELECT sku,status FROM provider_usage WHERE provider=?',(source,)).fetchall()
        if any(s in ('reserved','UNKNOWN') for _,s in entries):raise WorkerError('unsafe_resume')
        if (len(entries)>=scope['per_provider_requests']
                or len({k for k,_ in entries}|{subject})>scope['per_provider_companies']):
            raise WorkerError('request_budget')
        if any(k==subject for k,_ in entries):raise WorkerError('unsafe_resume')
    ledger=UsageLedger(service.worker.path,initialize=False,reservation_guard=guard)
    run=str(uuid4())
    ticket=ledger.reserve(product,run,channel,subject,0,limits)
    time.sleep(ledger.wait_seconds(ticket))
    if current(service.owner,service.worker)!=scope or service.authorize()[0]!=base:
        ledger.finish(ticket,'network_error')
        raise WorkerError('authorization_scope')
    return dict(ticket=ticket,run=run,query=query)


def finish_form(service,provider,ticket,run,outcome):
    # A public form has no raw API response here. Only record observed UI outcome.
    # Do not invent an HTTP status, expose browser tokens, or import coordinates.
    if outcome not in ('shown','no_candidate','refused','unavailable'):raise ValueError('form')
    scope=current(service.owner,service.worker)
    _,actor=service.authorize()
    ledger=UsageLedger(service.worker.path,initialize=False)
    with ledger.connect() as db:
        pending=db.execute("""SELECT 1 FROM provider_usage WHERE provider=? AND run_id=?
            AND id=? AND status='reserved' AND operation='public_form'""",(PREFIX+provider,run,ticket)).fetchone()
    if not pending:raise WorkerError('unsafe_resume')
    service.audit(scope,actor,str(uuid4()),'map_form_observation',
                  dict(provider=provider,usage_id=ticket,observed=outcome,grant=scope['revision']))
    ledger.finish(ticket,'ok' if outcome in ('shown','no_candidate') else 'network_error')
