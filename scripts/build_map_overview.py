"""Regenerate public display geometry only, from a local world-atlas 2.0.2 folder.

Run with the installed package directory as sole argument. Natural Earth 4.1.0
via https://github.com/topojson/world-atlas (ISC). No network or workspace data.
"""
import json
from pathlib import Path
import sys
import shapely


def generate(package,dest):
    spec=json.loads((package/'package.json').read_bytes())
    if (spec['name'],spec['version'])!=('world-atlas','2.0.2'):raise ValueError('wrong atlas')
    atlas=json.loads((package/'countries-10m.json').read_bytes())
    sx,sy=atlas['transform']['scale']
    dx,dy=atlas['transform']['translate']
    arcs={}
    def arc(idx):
        if idx<0:return arc(~idx)[::-1]
        if idx not in arcs:
            x=y=0
            pts=[]
            for a,b in atlas['arcs'][idx]:
                x+=a
                y+=b
                pts.append((x*sx+dx,y*sy+dy))
            line=shapely.LineString(pts)
            left,bottom,right,top=line.bounds
            regional=left<145 and right>70 and top>-14 and bottom<60
            # Shared arcs are simplified just once, to keep adjacent borders aligned.
            simple=line.simplify(.016 if regional else .095,preserve_topology=False)
            arcs[idx]=[(round(a,4),round(b,4)) for a,b in simple.coords]
        return arcs[idx]
    output=[]
    for country in atlas['objects']['countries']['geometries']:
        tag=country.get('id','')
        polygons=country.get('arcs',[])
        if country['type']=='Polygon':polygons=[polygons]
        for polygon in polygons:
            rings=[]
            for chain in polygon:
                ring=[]
                for idx in chain:
                    ring.extend(arc(idx)[1:] if ring else arc(idx))
                if len(ring)>=4:rings.append(ring)
            if not rings:continue
            surface=shapely.Polygon(rings[0])
            if surface.area<(.00075 if tag in ('156','458','702','704') else .008):continue
            output.append([tag,rings])
    if not {'156','458','702','704'}.issubset({r[0] for r in output}):raise ValueError('incomplete')
    (dest/'map-countries.json').write_bytes((json.dumps(output,separators=(',',':'))+'\n').encode())
    (dest/'world-atlas-LICENSE.txt').write_bytes((package/'LICENSE').read_bytes())
    print(len(output),'land polygons')


if __name__=='__main__':
    generate(Path(sys.argv[1]),Path(__file__).resolve().parents[1]/'desktop/src/api')
