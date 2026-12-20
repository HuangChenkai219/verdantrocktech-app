"""Independently bound manual Vietnam source approval in the local Owner workspace."""
from datetime import timedelta
import sys
import dev_cidb_review as review

TITLE = 'VN-LEAD-SOURCE-01'
KIND = 'vn_materials_standing_v1'
ACTION = 'vn_materials_review'
PROMPT = ('越南 · 仅本机手动采集\n'
          '确认持有适用使用依据。仅限工贸部 ASEM 企业目录、建设经济研究院和省级建设主管部门公开建材公告、'
          '明确关联企业的公开官网业务和联系页。限企业名称、地址、业务、产品、注册标识、公开企业电话或邮箱和来源证据。'
          '允许内部去重、补全及正式线索读写。保留出处。\n'
          '有效 90 天，每 UTC 日合计最多 180 次，间隔至少 3 秒，零费用。本机加密留存最多 30 天。'
          '不含 CRM、导出、营销、定时或绕过访问限制。是否批准？')


def policy(binding, key, now):
    return dict(binding=binding,revision=key,issued_at=now.isoformat(),valid_until=(now+timedelta(days=90)).isoformat(),
                country='VN',provider='vn_materials',daily=180,interval=3,retention_days=30,cost=0,
                products=['asemconnectvietnam.gov.vn:enterprise_directory','kinhtexaydung.gov.vn:materials',
                          'provincial_construction_departments:public_materials','linked_company_sites:business_contact'],
                fields=['company','address','business_type','product','registration','phone','email','provenance'],
                actions=['discover','read','associate_vn','enrich','formal_read','formal_write'],
                attribution=True,automatic=False,crm=False,export=False,marketing=False,revoked=False)


def current(owner, worker):
    return review.current(owner,worker,rules=sys.modules[__name__])


def issue():
    return review.issue(rules=sys.modules[__name__])
