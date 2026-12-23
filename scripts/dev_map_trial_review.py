"""Attended, short-lived, zero-cost address evaluation, separate from map URLs."""
from datetime import timedelta
import sys
import dev_cidb_review as review

TITLE='LEAD-MAP-02 · 三家免费小样本测试'
KIND='manual_geocoding_trial_v1'
ACTION='manual_geocoding_trial_review'
PROMPT=('确认具有适用许可，仅限免费测试额度，禁止付费与超额。天地图、丰图仅广东；Geoapify 仅新加坡、马来西亚、越南。\n'
        '仅限本次手动验证，最多两小时。每家最多 6 家已有正式企业、12 次请求，间隔至少 3 秒。'
        '只发送公开企业名、城市或公开业务地址，不发送联系人、电话、内部标识或设备位置。\n'
        '结果只在内存比对，保留匿名统计和必要调用指纹，不留存平台坐标，不改正式企业或 CRM。是否批准？')


def policy(binding,key,now):
    return dict(binding=binding,revision=key,issued_at=now.isoformat(),
        valid_until=(now+timedelta(hours=2)).isoformat(),cost=0,free_trial_only=True,
        markets=dict(tianditu=['CN'],sfmap=['CN'],geoapify=['SG','MY','VN']),
        fields=['public_business_name','city','public_business_address'],per_provider_companies=6,
        per_provider_requests=12,interval=3,actions=['attended_geocode_test','anonymous_metrics'],
        save_coordinates=False,store_response=False,automatic=False,crm=False,export=False,revoked=False)


def current(owner,worker):
    return review.current(owner,worker,rules=sys.modules[__name__])


def issue():
    return review.issue(rules=sys.modules[__name__])
