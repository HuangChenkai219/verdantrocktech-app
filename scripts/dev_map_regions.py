"""Display-only outlines from the existing local geographical grant.

These shapes never become enterprise coordinates, addresses or matching evidence.
"""
from contextlib import closing
from functools import lru_cache
import re
import sqlite3

import shapely
from dev_map_index import singapore
from dev_map_layers import open_geo
from dev_map_places import file_for,VERSION

CITIES=('珠海市','深圳市','广州市','佛山市','中山市','阳江市','湛江市')
MY_STATES=('柔佛州','吉打州','吉兰丹州','马六甲州','森美兰州','彭亨州','槟城州','霹雳州','玻璃市州',
           '沙巴州','砂拉越州','雪兰莪州','登嘉楼州','吉隆坡联邦直辖区','布城联邦直辖区','纳闽联邦直辖区')
SABAH=('tawau division','sandakan division','interior division','west coast division','kudat division')
# Names in the physical download differ from the province labels used by the
# directory. Keep historical province aliases in the existing client resolver.
VN_LABELS={'北宁市':'北宁省','广宁市':'广宁省','同奈市':'同奈省','多乐省':'得乐省',
           '金甌省':'金瓯省','多樂省':'得乐省','西寧省':'西宁省','嘉萊省':'嘉莱省'}


def outline(cc,label,geometry):
    # Preserve holes. These simplified polygons are for viewing only, at city
    # scale. No generated centroid or apparent location is exposed to the API.
    simple=geometry.simplify(.0008 if cc in ('CN','SG') else .003,preserve_topology=True)
    parts=[]
    for polygon in shapely.get_parts(simple):
        if polygon.geom_type!='Polygon' or polygon.is_empty:continue
        rings=[]
        for ring in [polygon.exterior,*polygon.interiors]:
            coords=[(round(x,6),round(y,6)) for x,y in ring.coords]
            if len(set(coords))>=3:rings.append(coords)
        if rings:parts.append(rings)
    if not parts:return None
    return dict(country=cc.lower(),label=label,shape=parts)


def read_shapes(db,cc):
    level=5 if cc=='CN' else 4
    grouped={}
    sabah={}
    aliases={}
    for ref,name in db.execute('SELECT ref,name FROM aliases'):
        aliases.setdefault(ref,set()).add(name)
    for ref,rank,raw in db.execute('SELECT ref,level,wkb FROM boundary WHERE level IN (4,5)'):
        names=aliases.get(ref,set())
        if cc=='MY' and rank==5:
            for area in names.intersection(SABAH):sabah[area]=shapely.from_wkb(raw)
        if rank!=level:continue
        if cc=='CN':labels=names.intersection(CITIES)
        elif cc=='MY':
            labels={name for name in MY_STATES if name.removesuffix('联邦直辖区') in names}
        else:
            labels={VN_LABELS.get(name,name) for name in names if re.fullmatch('[一-龥]{1,8}[市省]',name)}
        if len(labels)!=1:continue
        label=labels.pop()
        if label in grouped:grouped[label]=None
        else:grouped[label]=shapely.from_wkb(raw)
    if cc=='MY' and len(sabah)==len(SABAH) and '沙巴州' not in grouped:
        grouped['沙巴州']=shapely.union_all(list(sabah.values()))
    return [feature for label,geom in sorted(grouped.items()) if geom is not None
            and (feature:=outline(cc,label,geom)) is not None]


@lru_cache(maxsize=4)
def cached_shapes(cc,path,stamp):
    with closing(open_geo(path)) as db:
        if db.execute('SELECT version,market FROM metadata').fetchone()!=(VERSION,cc):return []
        return read_shapes(db,cc)


def regions(root,markets):
    result=[]
    for cc in ('CN','MY','VN'):
        if cc.lower() not in markets:continue
        path=file_for(root,cc)
        if path.is_file() and not path.is_symlink():
            try:result.extend(cached_shapes(cc,path,path.stat().st_mtime_ns))
            except (OSError,sqlite3.Error,shapely.errors.GEOSException):continue
    if 'sg' in markets:
        shape=singapore()
        if shape is not None and (item:=outline('SG','新加坡',shape)):result.append(item)
    return result
