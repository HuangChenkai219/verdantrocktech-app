"""Admission continuity. A routing key is not proof that a company still owns the row."""
from datetime import datetime
from hashlib import sha256
import json
import re
import unicodedata

from dev_company_records import complete
from dev_cidb import stored_evidence
from dev_refresh_review import anchor
from verdantrock_leads.lead_collection.cn_identity import credit_code, identity
from verdantrock_leads.lead_collection.contracts import fingerprint
from verdantrock_leads.lead_collection.vn_yellow import tax_number
from verdantrock_leads.worker.contracts import WorkerError


def material_bytes(cc,row):
    return stored_evidence(row) if cc=='my' else json.dumps(row,sort_keys=True).encode()


def normalized(value):
    return ' '.join(unicodedata.normalize('NFKC',str(value or '')).casefold().split())


def contacts(row):
    numbers=[row.get('phone'),*(row.get('phones') or [])]
    values={re.sub(r'[^0-9]','',str(p)) for p in numbers if p}
    values.add(normalized(row.get('email')))
    return values-{''}


def certificates(row):
    doc=row.get('cidb') or {}
    return {normalized(p.get('pps')) for p in doc.get('evidence',[]) if normalized(p.get('pps'))}


def edition_proofs(row,*,sealed=False):
    # Keep 2024 proof separate from 2025. An unchanged historical certificate
    # does not identify an unrelated replacement in the newest publication.
    output={}
    for evidence in row['cidb']['evidence']:
        url=evidence['source'].partition('#')[0]
        pps=normalized(evidence.get('pps'))
        if not pps:continue
        key=fingerprint(['cidb-v1',url,row['enterprise_id'],normalized(row['name']),
                         normalized(row['address']),normalized(evidence.get('address')),pps]) if sealed else pps
        output.setdefault(url,set()).add(key)
    return {k:sorted(v) for k,v in output.items()}


def same_editions(left,right):
    return bool(left) and left.keys()==right.keys() and all(
        not set(values).isdisjoint(right[k]) for k,values in left.items())


def eligible(cc,row,token):
    if (not row or row.get('country_code')!=cc.upper() or not row.get('enterprise_id')
            or not complete(row) or not row.get('segments')
            or any(row.get(k) for k in ('held','identity_conflict','private','restricted',
                                        'restricted_fields','private_fields'))):
        return False
    if cc=='vn' and not tax_number(row.get('tax_id') or ''):return False
    if cc=='my':
        numbers=certificates(row)
        primary=normalized((row.get('cidb') or {}).get('pps'))
        # Older projections can have only the per-publication proofs. A display
        # certificate, when present, must also occur in those verified proofs.
        if not numbers or (primary and primary not in numbers):return False
    return anchor(row)==token


def safe_match(cc,candidate,old,token):
    if not eligible(cc,candidate,token):return False
    if not old:
        # VN anchors bind the tax ID itself. CN keys only encode a USCC when it
        # passed the check digit test. MY's directory ID always derives from a name.
        code=credit_code(candidate.get('uscc')) if cc=='cn' else ''
        return cc=='vn' or bool(code and identity(candidate['name'],code)==candidate['enterprise_id'])
    if not eligible(cc,old,token):return False
    if any(old.get(k) and not candidate.get(k) for k in ('phone','email','tax_id','uscc','registration_id')):
        return False
    if any(old.get(k) and normalized(candidate.get(k))!=normalized(old[k])
           for k in ('uscc','tax_id','registration_id','registration','registration_no')):
        return False
    address=normalized(old['address'])==normalized(candidate['address'])
    contact=not contacts(old).isdisjoint(contacts(candidate))
    name=normalized(candidate['name'])==normalized(old['name'])
    if cc=='vn':return (name and (address or contact)) or (address and contact)
    if cc=='my':
        # Some certificate numbers are shared across different legal entities.
        return name and (address or contact) and same_editions(edition_proofs(old),edition_proofs(candidate))
    if cc=='cn':
        if credit_code(old.get('uscc')):
            return name or (address and contact)
        return name and address and contact
    return False


def source_row(p,cc,scope,eid,ref,now):
    """Never open an expired projection, even if the file is awaiting cleanup."""
    if (ref.get('grant')!=scope['revision'] or datetime.fromisoformat(ref['until'])<=now()):
        return None
    # CIDB stored the protected file hash. The other directories hash their projection.
    if cc=='my' and sha256(p.path(ref['file']).read_bytes()).hexdigest()!=ref['sha256']:
        raise WorkerError('source_version_changed')
    if datetime.fromisoformat(ref['until'])<=now():return None
    raw=p.load_blob(scope,eid,ref['file'])
    if cc!='my' and sha256(raw).hexdigest()!=ref['sha256']:
        raise WorkerError('source_version_changed')
    row=json.loads(raw)
    if row.get('enterprise_id')!=eid or row.get('country_code')!=cc.upper():
        raise WorkerError('source_version_changed')
    return row


def cidb_proof(row,ref):
    return dict(ref=ref['sha256'],projection=sha256(stored_evidence(row)).hexdigest(),
                keys=edition_proofs(row,sealed=True))


def compare(cc,eid,row,token,ref,body,old,proof=None):
    """Return (matched, changed). Unknown is different from a verified no-change."""
    if row.get('enterprise_id')!=eid or not eligible(cc,row,token):return False,None
    if old is not None:
        return safe_match(cc,row,old,token),material_bytes(cc,old)!=body
    digest=sha256(body).hexdigest()
    if cc=='my':
        if not proof or proof.get('ref')!=ref.get('sha256'):return False,None
        if proof.get('projection')==digest:return True,False
        return same_editions(proof.get('keys',{}),edition_proofs(row,sealed=True)), True if proof.get('projection') else None
    if cc in ('cn','vn') and digest==ref.get('sha256'):
        # Same full approved projection, not just the previous name-derived ID.
        return True,False
    return safe_match(cc,row,None,token),True if re.fullmatch('[a-f0-9]{64}',ref.get('sha256') or '') else None
