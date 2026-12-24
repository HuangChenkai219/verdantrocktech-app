"""CRM-owned profile sections and local calendar rules. No Provider access."""
from datetime import datetime, timezone
import unicodedata


def canonical(text):
    return ' '.join(unicodedata.normalize('NFKC', text or '').casefold().split())


def validate_sections(value, old, referenced_sites):
    sites = value['sites']
    keys = {site['id'] for site in sites}
    if len(keys) != len(sites) or len({canonical(s['name']) for s in sites}) != len(sites):
        raise ValueError('duplicate_site')
    if not referenced_sites <= keys:
        raise ValueError('site_has_history')
    primary = set()
    for item in (*value['contacts'], *value['demands']):
        site = item.get('site_id')
        if site is not None and site not in keys:
            raise ValueError('site_not_found')
        if item.get('primary'):
            if site in primary:
                raise ValueError('duplicate_primary')
            primary.add(site)
    if old and old.get('independent_basis') and not value.get('independent_basis'):
        raise ValueError('independent_basis_required')


def search_values(value):
    fields = [value.get(k) for k in ('name','registration_id','address','industry')]
    for section, names in (('sites',('name','address')),('contacts',('name','role','phone','title','email','wechat')),
                           ('demands',('product','scenario'))):
        fields.extend(item.get(k) for item in value.get(section,[]) for k in names)
    return canonical(' '.join(v for v in fields if v))


def instant(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError('timezone_required')
    return stamp.astimezone(timezone.utc)


def reminder(due, requested=None):
    if requested and instant(requested) > instant(due):
        raise ValueError('reminder_after_due')
    return requested or due


def buckets(value, at):
    """Today includes elapsed appointments; upcoming covers the next seven local dates."""
    due = instant(value['due_at'])
    diff = (due.astimezone().date() - at.astimezone().date()).days
    keys = ['pending']
    if diff == 0:
        keys.append('today')
    if 0 < diff <= 7:
        keys.append('upcoming')
    if due < at:
        keys.append('overdue')
    if instant(value.get('remind_at') or value['due_at']) <= at:
        keys.append('due')
    return keys


def updated_plan(old, command, timestamp):
    """Build a new event; the previous row is immutable even on reschedule."""
    action = command['action']
    if old['status'] != 'planned':
        raise ValueError('terminal_plan')
    value = dict(old, action=action)
    if action == 'reschedule':
        if not command.get('due_at') or command.get('result') or command.get('followed_at'):
            raise ValueError('invalid_plan_change')
        value.update(due_at=command['due_at'],remind_at=reminder(command['due_at'],command.get('remind_at')),
                     content=command.get('content') or old['content'])
    else:
        if command.get('due_at') or command.get('remind_at') or command.get('content'):
            raise ValueError('invalid_plan_change')
        if action == 'complete' and not command['result']:
            raise ValueError('result_required')
        value.update(status='completed' if action=='complete' else 'cancelled',
                     followed_at=command.get('followed_at') or timestamp, result=command['result'],
                     remind_at=None)
    if action != 'complete' and any(command.get(k) for k in ('next_plan','next_due_at','next_remind_at')):
        raise ValueError('invalid_plan_change')
    if action == 'complete':
        for field in ('next_plan','next_due_at','next_remind_at','next_method'):
            value[field] = command[field]
    return value
