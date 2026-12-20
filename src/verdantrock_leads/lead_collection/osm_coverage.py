"""Transient SG cohort statistics. No external reads and no persistent contact index."""
from collections import defaultdict
from hashlib import sha256

from ..enrichment.contacts import parse_email, parse_phone
from ..enrichment.evidence import EvidenceManager
from .cross_source import _name_parts
from .osm_package import CONTACT_KEYS


def parsed_contacts(tags):
    for field in CONTACT_KEYS:
        kind = field.split(':')[-1]
        for raw in tags.get(field,'').split(';'):
            if not raw.strip():
                continue
            parsed = parse_phone(raw.strip(),'SG') if kind=='phone' else parse_email(raw.strip())
            if kind=='email' and parsed.business_prefix and parsed.normalized:
                EvidenceManager.validate_email_value(parsed.normalized)
            private=any(tags.get(k,'').strip().casefold() in ('yes','private','true','1')
                        for k in ('contact:private',kind+':private'))
            yield dict(field=field,kind=kind,normalized=parsed.normalized,reason=parsed.reason,
                       extension=parsed.extension,plan_valid=parsed.plan_valid,private=private)


class Coverage:
    """Keep only object counts, opaque keys and a bounded sample while streaming."""
    def __init__(self):
        self.objects={}
        self.contacts=defaultdict(set)
        self.samples={}

    def observe(self, candidate, levels):
        key=candidate.source_record_id
        if key in self.objects:
            return  # way plus its assembled area
        tags=candidate.metadata['tags']
        name=_name_parts(tags.get('operator') or candidate.company_name,'SG')[0]
        if not name:
            return
        label=sha256(name.encode()).digest()
        parsed=list(parsed_contacts(tags))
        kinds={item['kind'] for item in parsed}
        valid=set()
        for item in parsed:
            if item['private'] or not item['normalized']:
                continue
            token=sha256((item['kind']+'|'+item['normalized'].casefold()).encode()).digest()
            self.contacts[token].add(label)
            valid.add(token)
        self.objects[key]=(levels,label,bool(candidate.address),kinds,valid)
        if any(item['private'] for item in parsed):
            return
        rank=('A' not in levels,'C' not in levels,not valid,key)
        if len(self.samples)<50 or rank<max(self.samples):
            candidate.metadata['levels']=levels
            self.samples[rank]=candidate
            if len(self.samples)>50:
                self.samples.pop(max(self.samples))

    def sample(self,limit):
        return {r.source_record_id:r for _,r in sorted(self.samples.items())[:limit]}

    def summary(self):
        result={}
        strict=set()
        for level in 'ABC':
            cohort=[obj for obj in self.objects.values() if level in obj[0]]
            reachable={label for _,label,_,_,tokens in cohort
                       if any(len(self.contacts[token])==1 for token in tokens)}
            if level=='A':
                strict=reachable
            result[level]=dict(objects=len(cohort),names=len({o[1] for o in cohort}),
                address=sum(o[2] for o in cohort),phone=sum('phone' in o[3] for o in cohort),
                email=sum('email' in o[3] for o in cohort),any_contact=sum(bool(o[3]) for o in cohort),
                new_objects=sum('A' not in o[0] for o in cohort),contactable_labels=len(reachable),
                new_contactable_labels=len(reachable-strict))
        return result
