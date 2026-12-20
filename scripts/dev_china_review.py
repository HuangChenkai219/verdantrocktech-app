"""Signed mainland China product grant for the local manual collection entry."""
from datetime import timedelta
import sys

import dev_cidb_review as review

TITLE = 'CN-LEAD-01'
KIND = 'cn_gd_readymix_standing_v1'
ACTION = 'cn_gd_readymix_review'
ROUTES = {
    'yf_active': 'https://www.yunfu.gov.cn/zjj/gsgg/tzgg/content/post_1928036.html',
    'zj_notice': 'https://www.zhanjiang.gov.cn/zjj/gkmlpt/content/2/2199/post_2199237.html',
    'zj_xls': 'https://www.zhanjiang.gov.cn/attachment/0/282/282831/2199236.xls',
    'zj_history': 'https://www.zhanjiang.gov.cn/zjsfw/bmdh/jsxxw/zwgk/tzgg/content/post_2113372.html',
}
PROMPT = ('中国大陆 · 广东住建公开名录 · 仅本机手动采集\n'
          '仅在已取得对应许可时批准。仅限云浮在产搅拌站名单（已取得云浮市政府办公室书面同意）、湛江预拌混凝土资质新旧公告和新表附件（已取得允许本用途的专项许可）。'
          '仅处理企业名称、分类型地址、生产或资质类别、信用代码、企业业务电话邮箱、状态及出处。'
          '允许本机去重补全、正式线索读写和署名展示。\n'
          '90 天，每 UTC 日合计最多 30 次、间隔至少 3 秒、本机加密留存最多 30 天、零费用。'
          '不含个人或监管电话、CRM、导出、营销、定时及绕过访问限制。是否批准？')


def policy(binding,key,now):
    return dict(binding=binding,revision=key,issued_at=now.isoformat(),valid_until=(now+timedelta(days=90)).isoformat(),
                country='CN',provider='cn_gd_readymix',daily=30,interval=3,retention_days=30,cost=0,
                products=dict(ROUTES),fields=['company','address','address_type','business_type','uscc',
                                             'phone','email','status','provenance'],
                actions=['read','associate_cn','enrich','formal_read','formal_write'],attribution=True,
                automatic=False,crm=False,export=False,marketing=False,revoked=False)


def current(owner,worker):
    return review.current(owner,worker,rules=sys.modules[__name__])


def issue():
    return review.issue(rules=sys.modules[__name__])

# These are separate rediscovered government publication endpoints, not redirect targets.
EXTRA={
    'yf_publication':'https://www.yunfu.gov.cn/yfzjj/gkmlpt/content/1/1928/post_1928037.html',
    'zj_published_xls':'https://www.zhanjiang.gov.cn/zjj/attachment/0/284/284221/2199237.xls',
}


def extra_rules(parent):
    from types import SimpleNamespace

    def supplement(binding,key,now):
        if binding!=parent['binding']:
            raise review.WorkerError('authorization_scope')
        return dict(parent,revision=key,parent_revision=parent['revision'],issued_at=now.isoformat(),
                    products=dict(EXTRA),additional_requests=2,once_per_endpoint=True)
    return SimpleNamespace(KIND='cn_gd_publication_addresses_v1',ACTION='cn_gd_publication_review',
        TITLE=TITLE+' · 补充地址',policy=supplement,
        PROMPT=('仅补充同一批广东住建资料的两个官方地址。确认原许可覆盖。\n'
                '云浮政务公开页 1928037 · 湛江公告主附件 284221。每个地址仅一次，共最多两次。'
                '同一账本、原 30 次日限额、间隔至少 3 秒、原到期日及字段用途、本机加密最多 30 天，零费用。'
                '保留 915，不重发原地址。不含个人或监管电话、CRM、导出、营销、定时和绕过限制。是否批准？'))


def additional(owner,worker):
    parent=current(owner,worker)
    return review.current(owner,worker,rules=extra_rules(parent))


def issue_additional():
    import windows_dev as w
    from dev_local_owner import DevLocalOwner
    from verdantrock_leads.worker.service import WorkerService
    directory=w.local_workspace(create=False)
    parent=current(DevLocalOwner(directory),WorkerService(directory/'worker.sqlite3'))
    return review.issue(rules=extra_rules(parent))
