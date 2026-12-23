import {useMemo, useRef, useState} from 'react';
import type {LeadDto} from './contracts';
import {basemapPath, fitBounds, locationClusters, moveBounds, point, roadPath, type Coordinates, type MapBounds, type MapPoint, type MapPolygons} from './place-map';
import './place-map.css';

export interface DisplayPlace extends MapPoint {
  name: string;
  precision: string;
  attribution: string;
  ownerId?: string;
  ownerName?: string;
}

interface Props {
  rows?: readonly LeadDto[];
  locations?: readonly DisplayPlace[];
  initialBounds?: MapBounds;
  basemap?: 'SG';
  onOpen?: (id: string) => void;
  onSearchArea?: (bounds: MapBounds) => void;
}

const size = {width: 660, height: 345};
declare const __SG_BASEMAP_POLYGONS__: MapPolygons | null;
declare const __SG_OSM_ROADS__: readonly (readonly Coordinates[])[] | null;

export function PlaceMap({rows, locations, initialBounds, basemap, onOpen, onSearchArea}: Props) {
  const points = useMemo<readonly DisplayPlace[]>(() => locations ?? (rows ?? []).flatMap(row => {
    const coordinates = point(row);
    return coordinates ? [{id: row.id, coordinates, name: row.fields.company_name || row.id,
      attribution: row.attribution, precision: row.synthetic ? '隔离合成坐标 · 精度未知' : '来源坐标 · 精度未知'}] : [];
  }), [locations, rows]);
  const fittedBounds = useMemo(() => initialBounds ?? fitBounds(points), [initialBounds, points]);
  const [viewport, setViewport] = useState<MapBounds | null>(null);
  const [selected, setSelected] = useState<string[] | null>(null);
  const drag = useRef<{x: number; y: number; bounds: MapBounds} | null>(null);
  const bounds = viewport ?? fittedBounds;
  const clusters = useMemo(() => locationClusters(points, bounds, size), [points, bounds]);
  const boundary = useMemo(() => basemap === 'SG' && typeof __SG_BASEMAP_POLYGONS__!=='undefined' && __SG_BASEMAP_POLYGONS__
    ? basemapPath(__SG_BASEMAP_POLYGONS__, bounds, size) : '', [basemap, bounds]);
  const roadsAvailable = basemap === 'SG' && typeof __SG_OSM_ROADS__!=='undefined' && __SG_OSM_ROADS__ !== null;
  const roads = useMemo(() => roadsAvailable && __SG_OSM_ROADS__ ? roadPath(__SG_OSM_ROADS__,bounds,size) : '', [roadsAvailable,bounds]);
  const selectedItems = points.filter(item => selected?.includes(item.id));
  const attributions = [...new Set(clusters.flatMap(cluster => cluster.items.map(item => item.attribution)).filter(Boolean))];
  const move = (x: number, y: number, zoom?: number) => setViewport(current => moveBounds(current ?? fittedBounds, x, y, zoom));
  const [west, south, east, north] = bounds;

  return <section className="card place-map" data-place-map>
    <div className="place-map__top">
      <div><h3>经营场所位置</h3><p>{roadsAvailable ? '新加坡离线地图 · 主要道路' : boundary ? '新加坡离线轮廓 · 道路图层未配置'
        : basemap ? '离线轮廓未装配 · 经纬度网格' : '经纬度网格 · 仅展示获准坐标'}</p></div>
      <div className="place-map__controls">
        <button className="btn btn--sm" type="button" aria-label="放大地图" onClick={() => move(0, 0, 0.7)}>＋</button>
        <button className="btn btn--sm" type="button" aria-label="缩小地图" onClick={() => move(0, 0, 1.4)}>－</button>
        <button className="btn btn--sm" type="button" onClick={() => {setViewport(null); setSelected(null);}}>重置视野</button>
        {onSearchArea && <button className="btn btn--sm" type="button" onClick={() => onSearchArea(bounds)}>查询当前视野</button>}
      </div>
    </div>
    <p className="place-map__hint">拖动地图或使用方向键平移。每个地点保留独立记录。</p>
    <svg viewBox={`0 0 ${size.width} ${size.height}`} className="place-map__surface"
      role="group" aria-label="已授权经营场所坐标图" tabIndex={0}
      onKeyDown={event => {
        const directions: Record<string, [number, number]> = {ArrowLeft: [-.15, 0], ArrowRight: [.15, 0],
          ArrowUp: [0, .15], ArrowDown: [0, -.15]};
        const direction = directions[event.key];
        if (!direction || event.target !== event.currentTarget) return;
        event.preventDefault();
        move(...direction);
      }}
      onPointerDown={event => {
        if (event.target !== event.currentTarget || event.button !== 0) return;
        drag.current = {x: event.clientX, y: event.clientY, bounds};
        event.currentTarget.setPointerCapture(event.pointerId);
      }}
      onPointerMove={event => {
        if (!drag.current) return;
        const rectangle = event.currentTarget.getBoundingClientRect();
        if (!rectangle.width || !rectangle.height) return;
        setViewport(moveBounds(drag.current.bounds, (drag.current.x - event.clientX) / rectangle.width,
          (event.clientY - drag.current.y) / rectangle.height));
      }}
      onLostPointerCapture={() => {drag.current = null;}}>
      {boundary && <path className="place-map__basemap" data-basemap="sg-boundary" d={boundary} fillRule="evenodd" pointerEvents="none"/>}
      {roads && <path className="place-map__roads" data-basemap="sg-osm-roads" d={roads} pointerEvents="none"/>}
      {[1, 2, 3, 4].map(index => <g key={index} className="place-map__grid" pointerEvents="none">
        <path d={`M${size.width * index / 5} 0V${size.height} M0 ${size.height * index / 5}H${size.width}`}/>
        <text x={size.width * index / 5 + 3} y={size.height - 5}>{(west + (east - west) * index / 5).toFixed(4)}°</text>
        <text x={4} y={size.height * index / 5 - 4}>{(north - (north - south) * index / 5).toFixed(4)}°</text>
      </g>)}
      {clusters.map(({key, x, y, items}) => {
        const label = items.length === 1 ? items[0].name : `${items.length} 个相邻地点`;
        const activate = () => {
          setSelected(items.map(item => item.id));
          if (items.length === 1 && items[0].ownerId) onOpen?.(items[0].ownerId);
        };
        return <g className="place-map__marker" key={key} transform={`translate(${x},${y})`} role="button"
          aria-label={`查看 ${label}`} tabIndex={0} onClick={activate}
          onKeyDown={event => {
            if (event.key !== 'Enter' && event.key !== ' ') return;
            event.preventDefault();
            activate();
          }}>
          <title>{label}</title><circle r={items.length > 1 ? 15 : 7}/>
          {items.length > 1 && <text textAnchor="middle" dominantBaseline="central">{items.length}</text>}
        </g>;
      })}
    </svg>
    {clusters.length === 0 && <p className="place-map__empty">当前视野暂无可显示坐标。仍可在列表查看未定位企业。</p>}
    {selectedItems.length > 0 && <ul className="place-map__selection" aria-label="已选地点">
      {selectedItems.map(item => <li key={item.id}>
        {item.ownerId && onOpen ? <button className="btn btn--text" type="button" onClick={() => onOpen(item.ownerId!)}>{item.name}</button> : <strong>{item.name}</strong>}
        <span>{item.precision} · {item.coordinates.map(value => value.toFixed(5)).join('，')}</span>
      </li>)}
    </ul>}
    {attributions.length > 0 && <p className="place-map__attribution">{attributions.join(' · ')}</p>}
    {roadsAvailable && <p className="place-map__attribution">道路数据 © OpenStreetMap contributors · BBBike · ODbL 1.0 · openstreetmap.org/copyright</p>}
    {boundary && <p className="place-map__attribution">轮廓数据 geoBoundaries · Urban Redevelopment Authority · ODbL 1.0 · 2016 年边界</p>}
  </section>;
}
