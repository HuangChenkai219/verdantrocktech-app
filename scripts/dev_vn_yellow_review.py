"""Independent manual approval for three public VN Yellow Pages categories."""
from datetime import timedelta
import sys

import dev_cidb_review as review

TITLE = 'VN-LEAD-YELLOWPAGES-05'
KIND = 'vn_yellowpages_standing_v1'
ACTION = 'vn_yellowpages_review'
PROMPT = ('越南黄页 · 仅本机手动采集\n'
          '确认持有适用使用依据及所需许可。仅限 trangvangvietnam.com（含 www）的管桩 491959、干混砂浆 3092245、'
          '商品混凝土 67210 分类分页及其关联企业详情。仅取企业名、地址、业务产品与角色、税号、公开业务电话、邮箱、网站及来源证据。'
          '允许与已获权的越南线索内部去重补全及正式读写，保留出处。\n'
          '90 天，每 UTC 日最多 360 次，间隔至少 3 秒，零费用，本机加密留存最多 30 天。'
          '不含 CRM、导出、营销、定时或绕过访问限制。是否批准？')


def policy(binding, key, now):
    return dict(binding=binding, revision=key, issued_at=now.isoformat(),
                valid_until=(now+timedelta(days=90)).isoformat(), country='VN', provider='vn_yellowpages',
                daily=360, interval=3, retention_days=30, cost=0, automatic=False, revoked=False,
                origins=['https://trangvangvietnam.com/', 'https://www.trangvangvietnam.com/'],
                categories=['491959', '3092245', '67210'], linked_listings_only=True,
                fields=['company','address','business_type','product','role','tax_id','phone','email','website','provenance'],
                actions=['discover','read','associate_vn','enrich','formal_read','formal_write'],
                attribution=True, crm=False, export=False, marketing=False)


def current(owner, worker):
    return review.current(owner, worker, rules=sys.modules[__name__])


def issue():
    return review.issue(rules=sys.modules[__name__])


if __name__ == '__main__':
    print('VN_YP_OWNER_APPROVED', issue()['valid_until'])
