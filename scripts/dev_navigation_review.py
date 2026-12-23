"""Independent, user-initiated browser handoff. Never grants a geocoding API."""
from datetime import timedelta
from types import SimpleNamespace

import dev_cidb_review
from verdantrock_leads.worker.contracts import WorkerError

KIND='manual_map_links_v1'
ACTION='manual_map_links_review'
PROVIDER='manual_map_links'
PROFILES={'manual':('amap','google'),'google':('google',),'trial':('amap','google')}


def review_scope(profile):
    if profile not in PROFILES:raise ValueError('profile')
    providers=PROFILES[profile]
    platforms='高德地图（中国大陆）、Google Maps（新马越）' if 'amap' in providers else 'Google Maps（新马越）'
    restrictions=('仅限开发小样本验证，不用于日常业务。最多 6 家、12 次浏览器打开。'
                  if profile=='trial' else '仅逐家手动使用。本轮开发验收最多 6 家、12 次浏览器打开。')
    def policy(binding,key,now):
        return dict(binding=binding,revision=key,issued_at=now.isoformat(),
                    valid_until=(now+timedelta(days=90)).isoformat(),provider=PROVIDER,
                    profile=profile,platforms=list(providers),cost=0,automatic=False,revoked=False,
                    actions=['selected_company_search','selected_address_search','map_destination','local_qr'],
                    fields=['public_business_name','country','city','public_business_address','destination_xy'],
                    trial_companies=6,trial_launches=12,keyed_api=False,batch=False,contact=False,
                    store_provider_content=False,crm=False,export=False,marketing=False)
    return SimpleNamespace(KIND=KIND,ACTION=ACTION,TITLE='LEAD-MAP-02 · 单家企业地图与导航',
        PROMPT=('确认具备相应平台与来源的适用依据。仅限 '+platforms+' 的官方网页链接和本机生成二维码。'
                '主动打开或扫码时只传所选企业的公开名称与城市、地址或确认的目的地坐标。'
                '不含电话、邮箱、内部标识或本机当前位置。\n'+restrictions+
                '\n有效 90 天，零费用。不含批量或自动查询、付费接口、采集保存地图返回内容、客户管理、导出或营销。是否批准？'),
        policy=policy)


def current(owner,worker):
    with owner.service.connect() as db:
        row=db.execute("SELECT json_extract(value,'$.profile') FROM objects WHERE kind=? ORDER BY rowid DESC LIMIT 1",
                       (KIND,)).fetchone()
    if not row or row[0] not in PROFILES:raise WorkerError('authorization_missing')
    return dev_cidb_review.current(owner,worker,rules=review_scope(row[0]))


def issue(profile):
    return dev_cidb_review.issue(rules=review_scope(profile))


def baidu_scope():
    """Separate approval. A previous AMap or Google signature cannot authorize Baidu."""
    def policy(binding,key,now):
        return dict(binding=binding,revision=key,issued_at=now.isoformat(),
            valid_until=(now+timedelta(days=90)).isoformat(),provider='baidu',country='CN',
            fields=['public_business_name','city','public_business_address','destination_xy'],
            actions=['selected_company_search','selected_address_search','map_destination','local_qr'],
            cost=0,automatic=False,revoked=False,batch=False,contact=False,device_location=False,
            keyed_api=False,store_provider_content=False,crm=False,export=False,marketing=False)
    return SimpleNamespace(KIND='baidu_map_qr_v1',ACTION='baidu_map_qr_review',
        TITLE='LEAD-MAP-05 · 百度地图单家扫码导航',
        PROMPT=('确认持有百度地图与来源的适用使用依据。仅限主动选择单家中国大陆正式企业，在本机生成百度地图二维码。'
                '扫码后仅传该企业的公开名称与城市、公开地址或目的地坐标。\n'
                '有效 90 天，零费用。不传电脑位置、联系方式或内部编号。不含批量查询、付费接口、平台结果留存、'
                '客户管理、导出或营销。保留原高德和 Google 范围。是否批准？'),policy=policy)


def baidu_current(owner,worker):
    return dev_cidb_review.current(owner,worker,rules=baidu_scope())


def issue_baidu():
    return dev_cidb_review.issue(rules=baidu_scope())
