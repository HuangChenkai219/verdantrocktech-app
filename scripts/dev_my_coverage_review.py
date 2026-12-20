"""Attended, independent MY supplement. Does not replace any source grant."""
from datetime import timedelta
import sys
import dev_cidb_review as review

TITLE = 'MY-LEAD-COVERAGE-02'
KIND = 'my_cream_standing_v1'
ACTION = 'my_cream_review'
PROMPT = ('马来西亚补充范围 · 仅本机手动采集\n'
          '确认持有适用依据，允许读取 CREAM 公开认证名单、公开来源明确关联的企业官网业务和联系页、'
          'MyHIJAU 销售商。限企业、地址、产品、认证及公开业务联系方式，允许与原 MY 来源内部匹配、补全、正式线索读写。\n'
          '有效 90 天，新增渠道每 UTC 日合计最多 180 次、间隔至少 3 秒，MyHIJAU 沿用原额度。'
          '本机加密保留最多 30 天，零费用，不含定时、营销、CRM 或导出。是否批准？')


def policy(binding, key, now):
    return dict(binding=binding, revision=key, issued_at=now.isoformat(),
        valid_until=(now+timedelta(days=90)).isoformat(), country='MY', provider='cream',
        origin='https://www.cream.my/cream-certification-services', daily=180, interval=3,
        retention_days=30, cost=0, automatic=False, crm=False, marketing=False, export=False, revoked=False,
        fields=['company','business_contact','address','product','certificate','business_type'],
        actions=['cream_public_list','linked_official_contact','linked_official_business',
                 'myhijau_seller_original_quota','associate_my','enrich','formal_write','formal_read'])


def current(owner, worker):
    return review.current(owner, worker, rules=sys.modules[__name__])


def issue():
    return review.issue(rules=sys.modules[__name__])
