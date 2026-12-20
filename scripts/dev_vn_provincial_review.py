"""Owner-approved provincial public records. Independent from ASEM and Yellow Pages."""
from datetime import timedelta
import sys
import dev_cidb_review as review

TITLE = 'VN-LEAD-PROVINCIAL-06'
KIND = 'vn_provincial_standing_v1'
ACTION = 'vn_provincial_review'
PROMPT = ('越南山罗省政府开放数据 · 仅本机手动采集\n'
          '确认持有适用使用依据。仅限 data.sonla.gov.vn 建材生产、登记、企业公开信息、建设许可及产品公示。'
          '复用获准越南资料和附件山罗样本，MaSoThue 仅限 S40 本地证据。'
          '限企业名称、税号、分类型地址、业务产品、公开企业电话邮箱、来源及公示证据，保留署名。'
          '允许内部跨来源去重、补全及正式线索读写。\n'
          '90 天，每 UTC 日最多 180 次，间隔至少 3 秒，零费用，本机加密留存最多 30 天。'
          '不含定时、CRM、导出、营销、绕过访问限制。是否批准？')


def policy(binding, key, now):
    return dict(binding=binding, revision=key, issued_at=now.isoformat(),
                valid_until=(now+timedelta(days=90)).isoformat(), country='VN',provider='vn_provincial',
                origins=['https://data.sonla.gov.vn/'], daily=180,interval=3,cost=0,retention_days=30,
                products=['production','registration','enterprises','construction_permits','conformity',
                          'VN-r44-sample:SL:local_only:masothue_S40_only'],
                fields=['company','tax_id','address','address_type','product','business_type','phone','email',
                        'provenance','notice'],
                actions=['discover','read','associate_vn','enrich','formal_read','formal_write'],
                attribution=True,automatic=False,crm=False,export=False,marketing=False,revoked=False)


def current(owner,worker):
    return review.current(owner,worker,rules=sys.modules[__name__])


def issue():
    return review.issue(rules=sys.modules[__name__])
