"""Independent Owner scope for offline cross-checks of existing enterprise locations."""
from datetime import timedelta
import sys
import dev_cidb_review as review

TITLE='LEAD-MAP-02 · 企业位置交叉核对'
KIND='local_map_references_v1'
ACTION='local_map_reference_review'
SOURCE='local_map_references'
PROMPT=('确认持有适用许可。仅限 MyGeoName 各州公开地名录、广东珠海/深圳/广州/佛山/中山/阳江/湛江生态环境部门的混凝土项目公告及附件、'
        'Global Energy Monitor 许可允许且无需登录的公开水泥设施资料。\n'
        '限地名、区划、道路、园区、企业与项目名、项目地址、坐标与坐标系、项目状态和出处。仅本机手动获取，匹配已有获准企业、审查与显示，保留署名。\n'
        '90 天，每 UTC 日合计最多 60 次，间隔至少 3 秒，本轮最多 500 MB，零费用。原件加密最多 30 天。'
        '不外发企业资料，不采个人信息，不新增企业，不含 CRM、导出、营销、绕过限制。是否批准？')


def policy(binding,key,now):
    return dict(binding=binding,revision=key,issued_at=now.isoformat(),
        valid_until=(now+timedelta(days=90)).isoformat(),provider=SOURCE,
        products=['mygeoname_state_gazetteers','guangdong_environment_public_concrete_projects',
                  'gem_open_licensed_public_cement_facilities_only'],
        cities=['珠海市','深圳市','广州市','佛山市','中山市','阳江市','湛江市'],
        fields=['geographic_name','area','street','industrial_park','enterprise_name','project_name',
                'project_address','coordinates','crs','project_state','attribution'],
        actions=['manual_retrieval','local_match','review','visible_existing_enterprise_map'],
        daily=60,interval=3,bytes=500_000_000,retention_days=30,cost=0,
        personal=False,login=False,crm=False,export=False,marketing=False,external_enterprise_data=False,
        automatic=False,lead_write=False,revoked=False)


def current(owner,worker):
    return review.current(owner,worker,rules=sys.modules[__name__])


def issue():
    return review.issue(rules=sys.modules[__name__])


if __name__=='__main__':
    print('MAP_REFERENCE_GRANTED',issue()['valid_until'])
