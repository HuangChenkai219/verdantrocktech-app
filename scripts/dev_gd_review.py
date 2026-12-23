"""Independent signed six-city products, with no inherited municipal grant."""
from datetime import timedelta
import sys

import dev_cidb_review as review
from verdantrock_leads.lead_collection.gd_six import PROVIDER, SEEDS, CITIES

TITLE = 'CN-LEAD-02 · 广东六城'
KIND = 'cn_gd_six_standing_v1'
ACTION = 'cn_gd_six_review'
PROMPT = ('仅在已持有适用依据及所需平台许可时批准。广东 · 珠海、深圳、广州、佛山、中山、阳江。\n'
          '省协会 2115 及所附名单、中国混凝土网六城公开列表分页与关联公开详情、中山住建 2467069、'
          '深圳住建指定生产企业公告及公开查询和公开数据表格、明确关联的企业官网公开业务和联系页。\n'
          '仅企业名、分类型地址、业务与角色、信用代码、企业电话邮箱、地区、时间和出处。'
          '本机手动采集、内部匹配补全、署名及正式线索读写。\n'
          '90 天，每 UTC 日合计最多 180 次，间隔至少 3 秒，本机加密留存最多 30 天，零费用。'
          '不含会员、登录、绕过限制、个人或监管信息、定时、CRM、导出和营销。是否批准？')


def policy(binding,key,now):
    return dict(binding=binding,revision=key,issued_at=now.isoformat(),
                valid_until=(now+timedelta(days=90)).isoformat(),country='CN',
                provider=PROVIDER,cities=dict(CITIES),products=dict(SEEDS),
                linked=['association_2115_lists','public_city_pages','public_company_entries',
                        'sz_public_query_tables','linked_official_business_contact'],
                fields=['company','address','address_type','business_type','role','uscc',
                        'business_phone','email','region','date','provenance'],
                actions=['read','associate_cn','enrich','formal_read','formal_write'],
                daily=180,interval=3,retention_days=30,cost=0,attribution=True,
                automatic=False,crm=False,export=False,marketing=False,revoked=False)


def current(owner,worker):
    return review.current(owner,worker,rules=sys.modules[__name__])


def issue():
    return review.issue(rules=sys.modules[__name__])
