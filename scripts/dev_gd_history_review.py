"""Independent, additive Owner scope. Never changes the CN-LEAD-02 grant or usage bucket."""
from datetime import timedelta
import sys

import dev_cidb_review as review
from verdantrock_leads.lead_collection.gd_six import PROVIDER, CITIES

TITLE='CN-LEAD-03 · 广东六城历史生产名录与官网补全'
KIND='cn_gd_six_history_v1'
ACTION='cn_gd_six_history_review'
HISTORY={
    'gd_green':'https://gdc-c.com/static/upload/file/20240710/1720578200466922.pdf',
    'gz_green':'https://zfcj.gz.gov.cn/attachment/7/7406/7406455/2575769.pdf',
    'sz_public_entry':'https://www.sz.gov.cn/cn/xxgk/zfxxgj/tzgg/content/mpost_12206823.html',
}
PROMPT=('确认持有适用依据及所需许可。仅珠海、深圳、广州、佛山、中山、阳江。\n'
        '指定省协会 1720578200466922.pdf、广州住建 2575769.pdf，省协会和六城市住建公开的同类生产、达标、资质名单与附件，'
        '深圳同一生产查询政府入口、已合法公开索引中的对应摘录、明确关联的企业官网。\n'
        '只取企业名、分类型地址、业务、证书状态及日期、信用代码、官网、企业电话邮箱、地区和出处。'
        '限本机手动采集、与原六城资料内部匹配补全、正式线索读写，保留署名。历史材料不代表当前在产。\n'
        '90 天，与原六城共享每 UTC 日 180 次，间隔至少 3 秒，加密留存最多 30 天，零费用。'
        '不含会员、登录、绕限、个人或监管信息、定时、CRM、导出及营销。是否批准？')


def policy(binding,key,now):
    return dict(binding=binding,revision=key,issued_at=now.isoformat(),
                valid_until=(now+timedelta(days=90)).isoformat(),country='CN',
                provider=PROVIDER,cities=dict(CITIES),products=dict(HISTORY),
                linked=['gd_association_production','six_housing_production_and_certificates',
                        'sz_government_production_lookup','attributed_public_extracts','linked_official_business_contact'],
                fields=['company','address','address_type','business_type','certificate_status','date','uscc',
                        'website','business_phone','email','region','provenance'],
                actions=['read','associate_cn','enrich','formal_read','formal_write'],
                daily=180,interval=3,retention_days=30,cost=0,attribution=True,
                automatic=False,crm=False,export=False,marketing=False,revoked=False)


def current(owner,worker):
    return review.current(owner,worker,rules=sys.modules[__name__])


def issue():
    return review.issue(rules=sys.modules[__name__])
