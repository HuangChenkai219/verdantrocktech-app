"""One time-limited owner decision for manual OpenFreeMap viewing only."""
from datetime import datetime,timedelta
from types import SimpleNamespace

import dev_cidb_review as review
import dev_map_review as base
from verdantrock_leads.worker.contracts import WorkerError

SOURCE='openfreemap_trial'
ORIGIN='https://tiles.openfreemap.org'
STYLE=ORIGIN+'/styles/liberty'
TILEJSON=ORIGIN+'/planet'
KIND='openfreemap_view_trial_v1'
ACTION='openfreemap_trial_review'


def rules(parent):
    def policy(binding,key,now):
        if binding!=parent['binding']:raise WorkerError('authorization_scope')
        return dict(binding=binding,revision=key,issued_at=now.isoformat(),
                    valid_until=min(now+timedelta(days=7),datetime.fromisoformat(parent['valid_until'])).isoformat(),
                    parent=parent['revision'],provider=SOURCE,origin=ORIGIN,style=STYLE,tilejson=TILEJSON,
                    actions=['interactive_trial','public_view_validation'],fields=['style','tile_metadata','vector_tile'],
                    daily=256,interval=.35,parallel=2,validation=6,bytes=2_000_000,cost=0,
                    automatic=False,offline_download=False,revoked=False)
    return SimpleNamespace(KIND=KIND,ACTION=ACTION,policy=policy,
        TITLE='企业地图 · OpenFreeMap 全球底图试用',
        PROMPT='仅供本人验证与主动浏览全球街道底图。确认有权代表本企业接受 openfreemap.org/tos/ 条款。\n'
               '仅 tiles.openfreemap.org 的 Liberty 样式、全球瓦片目录和公开地图瓦片。先验证最多 6 次，'
               '通过后才提供手动开关，默认关闭。7 天，每 UTC 日合计不超过 256 次，间隔至少 0.35 秒，'
               '最多 2 路并发，单响应上限 2 MB，费用 0 元。\n'
               '服务商可见 IP、应用标识和瓦片区域。企业名称、地址、搜索词、标记和路线不上传。'
               '无自动采集、批量下载或离线存档，失败回退本机底图。是否批准？')


def current(owner,worker):
    return review.current(owner,worker,rules=rules(base.current(owner,worker)))


if __name__=='__main__':
    from dev_map_assets import instance
    assets=instance()
    scope=review.issue(rules=rules(base.current(assets.owner,assets.worker)))
    print('approved until',scope['valid_until'])
