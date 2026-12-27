"""Local CRM responsibility labels. These are never identities or login grants."""
from pathlib import Path
from uuid import UUID,uuid4

from dev_company_records import account_binding,seal,unseal


FILE='crm-assignees-v1.dpapi'


def _binding(home,employee):
    return 'crm-assignees-v1:'+account_binding(home,employee)


def initialize(home:Path,employee,names):
    """Provision only a new, owner-bound file. Never rekey existing assignments."""
    if (employee['value'].get('role')!='admin' or not employee['value'].get('enabled')
            or not names or not all(isinstance(n,str) and n==n.strip() and 0<len(n)<=80 and n.isprintable() for n in names)
            or len(set(names))!=len(names)):
        raise ValueError('assignee_directory_invalid')
    entries=[dict(id=str(uuid4()) if i else employee['id'],name=name) for i,name in enumerate(names)]
    seal(home/FILE,_binding(home,employee),entries)


def directory(home:Path,employee):
    """Intersect with the current owner's CRM markets at read time."""
    path=home/FILE
    primary=employee['value']
    if not path.exists() or primary.get('role')!='admin' or not primary.get('enabled'):return [employee]
    try:
        entries=unseal(path,_binding(home,employee))
        if not entries or entries[0]['id']!=employee['id']:return [employee]
        if len({str(UUID(e['id'])) for e in entries})!=len(entries):return [employee]
        return [dict(employee,value=dict(primary,display_name=entries[0]['name'])),*[
            dict(id=entry['id'],value=dict(display_name=entry['name'],enabled=True,
                role='assignee',countries=list(primary['countries']))) for entry in entries[1:]
        ]]
    except (OSError,ValueError,TypeError,KeyError,IndexError):
        # Never guess a replacement ID or prevent reads of the original account.
        return [employee]
