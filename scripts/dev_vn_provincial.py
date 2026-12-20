"""Manual provincial open data in the existing VN workspace and Worker."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
import re
from uuid import uuid4

import d4_workspaces as workspaces
from dev_cidb import Certification
import dev_vn_provincial_review as review
from verdantrock_leads.worker.contracts import WorkerError
from verdantrock_leads.lead_collection.router import CountrySourceRouter
from verdantrock_leads.lead_collection.contracts import stable_id

SLUGS={
    'production':'du-lieu-danh-sach-cac-to-chuc-ca-nhan-khai-thac-san-xuat-vat-lieu-xay-dung-tren-dia-ban-tinh',
    'conformity':'du-lieu-cong-bo-hop-chuan',
    'registration':'du-lieu-ve-dang-ky-doanh-nghiep',
    'enterprises':'du-lieu-thong-tin-doanh-nghiep',
    'permits':'du-lieu-ve-cap-giay-phep-xay-dung-tren-dia-ban-1075',
    'register2025':'du-lieu-ve-dang-ky-doanh-nghiep-tren-dia-ban-tinh-tinh-den-28112025-1090',
}


class Provincial(Certification):
    source='vn_provincial'
    policy_reader=staticmethod(review.current)
    connect_timeout=16

    def __init__(self,owner,connection,verify):
        super().__init__(owner,connection,verify)
        self.cache=owner.directory/'vn-provincial-projections'

    def endpoint(self,key):
        match=re.fullmatch(r'([a-z0-9]+)_([1-9][0-9]{0,3})',key)
        if not match or match[1] not in SLUGS:
            raise WorkerError('authorization_scope')
        group,page=match.groups()
        return 'https://data.sonla.gov.vn/detail_data/'+SLUGS[group]+'?page='+page

    def active(self):
        try:
            self.authorize()
            return True
        except WorkerError as exc:
            if exc.code in ('authorization_missing','authorization_expired','authorization_revoked'):
                return False
            raise

    def read(self):
        from dev_vietnam import KIND
        scope,actor=self.authorize()
        with self.management.connect() as db:
            stored=[(k,json.loads(value)) for k,value in db.execute(
                    'SELECT natural_key,value FROM objects WHERE kind=? AND owner=? ORDER BY rowid DESC',
                    (KIND,actor.employee_id))]
        items={}
        for key,master in stored:
            ref=master.get('provincial_ref')
            if not ref or ref['grant']!=scope['revision'] or datetime.fromisoformat(ref['until'])<=self.worker.clock():
                continue
            raw=self.load_blob(scope,key,ref['file'])
            if sha256(raw).hexdigest()!=ref['sha256']:
                raise WorkerError('source_version_changed')
            row=json.loads(raw)
            if row['enterprise_id']!=key or row['country_code']!='VN':
                raise WorkerError('authorization_scope')
            if all(row.get(k) for k in ('name','address','address_type','company_type','segments')) and (row.get('phone') or row.get('email')):
                items[key]=row
        return items

    def run(self,update,materials):
        from dev_vn_provincial_scan import run
        with workspaces.file_lock(self.owner.directory/'dev-standing-review.lock'):
            scope,actor=self.authorize()
            self.check(scope)
            self.cleanup()
            plan=CountrySourceRouter.plan_vietnam(workspaces.ROOT/'config',country_code=scope['country'],provider=scope['provider'])
            return run(self,scope,actor,materials,plan,update)
