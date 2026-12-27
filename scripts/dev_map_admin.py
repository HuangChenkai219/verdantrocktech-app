"""One attended Natural Earth admin-1 import. No network from the desktop."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import d4_workspaces as ws
import dev_cidb_review as review
import dev_map_review as base
from dev_map_assets import MapAssets
from verdantrock_leads.worker.contracts import WorkerError

KEY='ne_admin1_10m'
URL='https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_admin_1_states_provinces.zip'


def rules(parent):
    def policy(binding,key,now):
        if binding!=parent['binding']:raise WorkerError('authorization_scope')
        end=min(now+timedelta(hours=24),datetime.fromisoformat(parent['valid_until']))
        return dict(binding=binding,revision=key,issued_at=now.isoformat(),valid_until=end.isoformat(),
                    parent=parent['revision'],provider=base.SOURCE,products={KEY:URL},bytes=25_000_000,
                    interval=parent['interval'],daily=parent['daily'],cost=0,automatic=False,requests=1,
                    actions=['internal_basemap'],fields=['regions','labels'],revoked=False)
    return SimpleNamespace(KIND='local_map_admin_once_v1',ACTION='local_map_admin_review',policy=policy,
        TITLE='企业地图 · 一次性补充行政区边界',
        PROMPT='仅下载 Natural Earth 官方省级边界 ZIP，1 次，最多 25 MB，零费用。\n'
               '仅在本机显示区域轮廓和地名，沿用地图用量账本，24 小时内有效。\n'
               '不发送企业资料、不新增采集任务、无自动联网。确认本次下载？')


def current(owner,worker):
    return review.current(owner,worker,rules=rules(base.current(owner,worker)))


class AdminAssets(MapAssets):
    policy_reader=staticmethod(current)
    single_download=True

    @staticmethod
    def allowance(key,used,prior):
        if key!=KEY or used or prior:raise WorkerError('unsafe_resume')
        return 25_000_000

    @staticmethod
    def permitted_url(key,url):
        return key==KEY and url==URL

    @staticmethod
    def path_for(directory,scope,key):
        if key!=KEY or scope['products']!={KEY:URL}:raise WorkerError('authorization_scope')
        return ws.safe_path(directory/'geography'/scope['parent']/(KEY+'.zip'))


def instance():
    from dev_local_owner import DevLocalOwner
    import windows_dev as w
    directory=w.local_workspace(create=False)
    connection=w.validate_local(directory)
    owner=DevLocalOwner(directory)
    owner.require_existing(connection)
    def verify(db):
        user=owner._current(db)
        return user if owner._reusable(db,user,connection,datetime.now(timezone.utc)) else None
    return AdminAssets(owner,connection,verify)


if __name__=='__main__':
    assets=instance()
    parent=base.current(assets.owner,assets.worker)
    with assets.worker.store.connect() as db:
        if db.execute("SELECT 1 FROM provider_usage WHERE provider=? AND operation=?",
                      (base.SOURCE,KEY)).fetchone():raise WorkerError('unsafe_resume')
    import sys
    if sys.argv[1:]==['--install']:
        # Resume only an already signed, unused import. Never show another confirmation.
        current(assets.owner,assets.worker)
    elif sys.argv[1:]:raise ValueError('arguments')
    else:review.issue(rules=rules(parent))
    result=assets.load(KEY)
    print('Admin boundaries:',result,flush=True)
    if result=='ok':
        file,digest=assets.verify_local(KEY)
        print('Verified archive',file.stat().st_size,digest)
