"""Build immutable Valhalla road tiles from the approved, on-disk region packages.

This is an attended, offline installation step. The desktop never launches a
builder or contacts a tile server. A failed stage cannot replace a valid graph.
"""
from contextlib import closing
import copy
import importlib.metadata
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from uuid import uuid4

from dev_map_layers import AREAS, open_geo
from dev_map_index import REV

ENGINE='3.9.3'
VERSION='auto-1-'+ENGINE


def graph_path(root,pack,digest):
    if pack not in AREAS or not re.fullmatch(r'[0-9a-f]{64}',digest):
        raise ValueError('invalid graph identity')
    return root/'drive'/(pack+'-'+VERSION+'-'+digest[:16])


def ready(root,pack,digest):
    try:
        path=graph_path(root,pack,digest)
        marker=path/'ready.json'
        if (not marker.is_file() or marker.stat().st_size>8192 or marker.is_symlink()
                or path.resolve()!=path.absolute()):return None
        meta=json.loads(marker.read_bytes())
        if (meta.get('version')!=VERSION or meta.get('pack')!=pack or meta.get('digest')!=digest
                or not isinstance(meta.get('tile_count'),int) or meta['tile_count']<1):return None
        tile=path/'tiles'/meta['sample_tile']
        if (tile.suffix!='.gph' or not tile.resolve().is_relative_to(path/'tiles')
                or not tile.is_file() or tile.stat().st_size==0):return None
        return path
    except (ValueError,TypeError,AttributeError,KeyError,OSError):
        return None


def settings(folder,*,building=False):
    if importlib.metadata.version('pyvalhalla')!=ENGINE:raise ValueError('route engine version')
    import valhalla
    config=copy.deepcopy(valhalla.get_config('',''))
    mj=config['mjolnir']
    mj.update(tile_dir=(folder/'tiles').as_posix(),tile_extract='',traffic_extract='',
              admin=(folder/'admin.sqlite').as_posix(),include_driving=True,
              # Keep the wheel's normal topology. Removing non-car edges invokes
              # graphfilter's aggregation pass, which fails on the Windows MY pack.
              # Only auto costing is exposed by the route service.
              include_bicycle=True,include_pedestrian=True,include_construction=False,
              # Use Valhalla's default cache policy. A hard LRU cap evicted
              # active tiles on MY long drives and during VN enhancement.
              max_cache_size=(512 if building else 240)*1024*1024,
              use_lru_mem_cache=False,lru_mem_cache_hard_control=False,concurrency=1 if building else 2)
    mj.pop('tile_url',None)
    mj['data_processing'].update(allow_alt_name=True,scan_tar=False,use_admin_db=True)
    for key in ('timezone','landmarks','transit_dir','transit_feeds_dir'):
        mj[key]=(folder/('unused-'+key)).as_posix()
    config['additional_data']['elevation']=(folder/'unused-elevation').as_posix()
    config['statsd'].pop('host',None)
    config['logging'].update(type='std_out' if building else '',color=False)
    return config


def execute(tool,folder,source,config_path):
    import psutil
    import valhalla
    if tool not in ('valhalla_build_admins','valhalla_build_tiles'):raise ValueError('unsupported tool')
    location=Path(valhalla.__file__).resolve().parent
    exe=location/'bin'/(tool+('.exe' if os.name=='nt' else ''))
    # The Windows wheel puts dependent DLLs next to the package, not in bin.
    # This PATH applies only to the builder child process.
    env=dict(os.environ,TEMP=str(folder),TMP=str(folder))
    if os.name=='nt':env['PATH']=str(location.parent/'pyvalhalla.libs')+os.pathsep+env.get('PATH','')
    command=[str(exe),'-c',str(config_path)]
    if tool.endswith('_tiles'):command.extend(['-j','1'])
    command.append(str(source))
    start=time.monotonic()
    peak=0
    with (folder/(tool+'.log')).open('xb') as log:
        proc=subprocess.Popen(command,cwd=folder,env=env,stdin=subprocess.DEVNULL,
                              stdout=log,stderr=subprocess.STDOUT,
                              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        child=psutil.Process(proc.pid)
        while proc.poll() is None:
            try:peak=max(peak,child.memory_info().rss)
            except psutil.NoSuchProcess:break
            time.sleep(.25)
        rc=proc.wait()
    if rc:raise RuntimeError(tool+' exit '+str(rc))
    return dict(seconds=round(time.monotonic()-start,2),peak_rss_bytes=peak)


def install(assets,pack):
    import d4_workspaces as ws
    import psutil
    if pack not in AREAS:raise ValueError('market')
    source,digest=assets.verify_local(pack)
    scope,_=assets.authorize()
    if 'internal_basemap' not in scope['actions'] or 'local_match' not in scope['actions']:
        raise ValueError('map_permission')
    with closing(open_geo(source.parent/f'{pack}-{REV}.sqlite3')) as geo:
        if geo.execute('SELECT rev,digest FROM metadata').fetchone()!=(REV,digest):
            raise ValueError('unbound map pack')
    target=ws.safe_path(graph_path(source.parent,pack,digest))
    target.parent.mkdir(exist_ok=True)
    with ws.file_lock(target.parent/(pack+'.lock')):
        if ready(source.parent,pack,digest):
            print(pack,'reused',flush=True)
            return
        if target.exists():raise ValueError('existing graph needs inspection')
        if psutil.disk_usage(str(target.parent)).free<8*1024**3:raise RuntimeError('disk capacity')
        staging=ws.safe_path(target.parent/(pack+'-'+str(uuid4())+'.building'))
        (staging/'tiles').mkdir(parents=True)
        cfg=staging/'valhalla.json'
        cfg.write_text(json.dumps(settings(staging,building=True)),encoding='utf8')
        meta=dict(version=VERSION,digest=digest,pack=pack)
        for tool in ('valhalla_build_admins','valhalla_build_tiles'):
            if assets.authorize()[0]!=scope:raise ValueError('stale map grant')
            print(pack,tool,'start',flush=True)
            meta[tool]=execute(tool,staging,source,cfg)
            print(pack,tool,meta[tool],flush=True)
            if tool.endswith('_admins'):
                with closing(open_geo(staging/'admin.sqlite')) as admin:
                    meta['sides']=admin.execute('SELECT drive_on_right,count(*) FROM admins GROUP BY drive_on_right').fetchall()
        tiles=list((staging/'tiles').rglob('*.gph'))
        if not tiles or any(t.stat().st_size==0 for t in tiles):raise RuntimeError('incomplete tile set')
        if assets.verify_local(pack)[1]!=digest or assets.authorize()[0]!=scope:raise ValueError('map source changed')
        meta.update(tile_count=len(tiles),sample_tile=tiles[0].relative_to(staging/'tiles').as_posix(),
                    tile_bytes=sum(t.stat().st_size for t in tiles))
        cfg.write_text(json.dumps(settings(target)),encoding='utf8')
        (staging/'ready.json').write_text(json.dumps(meta),encoding='utf8')
        os.rename(staging,target)
        print(pack,'ready',meta['tile_count'],meta['tile_bytes'],meta['sides'],flush=True)


if __name__=='__main__':
    from dev_map_assets import instance
    assets=instance()
    for region in sys.argv[1:]:install(assets,region)
