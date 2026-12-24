import {useId,useState,type KeyboardEvent} from 'react'
import {chartGeometry,type Day} from './overview-data'

const shortDate=(date:string)=>date.slice(5).replace('-','/')
const pointText=(point:Day)=>shortDate(point.date)+' 新增 '+point.count.toLocaleString('zh-CN')+' 家'

function TrendPlot({days,range,subject}:{days:Day[];range:7|30;subject:string}){
  const [hover,setHover]=useState<number|null>(null)
  const [keyboard,setKeyboard]=useState(false)
  const gradient=useId().replace(/:/g,'')
  const {points,max}=chartGeometry(days,range)
  const last=points.length-1
  const index=hover??last
  const selected=points[index]
  const line=points.map(({x,y})=>x+','+y).join(' ')
  const labels=range===7?[0,1,2,3,4,5,6]:[0,5,10,15,20,25,29]
  const peak=Math.max(...points.map(p=>p.count))
  const peakIndex=points.findIndex(p=>p.count===peak)
  function move(e:KeyboardEvent){
    const at=({ArrowLeft:index-1,ArrowRight:index+1,Home:0,End:last} as Record<string,number>)[e.key]
    if(at==null)return
    e.preventDefault()
    setKeyboard(true)
    setHover(Math.max(0,Math.min(last,at)))
  }
  return <div className="lo-plot" data-range={range}>
    <div className="lo-plot__area" role="slider" aria-label={'每日新增'+subject+'，左右方向键切换日期'}
      tabIndex={0} aria-valuemin={1} aria-valuemax={points.length} aria-valuenow={index+1}
      aria-valuetext={pointText(selected)} onKeyDown={move}
      onFocus={()=>setKeyboard(true)} onBlur={()=>{setKeyboard(false);setHover(null)}}
      onPointerMove={e=>{
        const box=e.currentTarget.getBoundingClientRect()
        setHover(Math.min(last,Math.max(0,Math.round(last*(e.clientX-box.left)/box.width))))
      }}
      onPointerLeave={()=>{if(!keyboard)setHover(null)}}>
      {[0,1,2,3,4].map(i=><div className="lo-gridline" key={i} style={{top:(100-i*25)+'%'}} aria-hidden>
        <span>{(max*i/4).toLocaleString('zh-CN')}</span>
      </div>)}
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <defs><linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="currentColor" stopOpacity=".20"/>
          <stop offset="100%" stopColor="currentColor" stopOpacity=".015"/>
        </linearGradient></defs>
        <polygon fill={'url(#'+gradient+')'} points={'0,100 '+line+' 100,100'}/>
        <polyline points={line} fill="none" stroke="currentColor" strokeWidth="2.25" strokeLinejoin="round" vectorEffect="non-scaling-stroke"/>
      </svg>
      {points.map((p,i)=>(range===7||p.count>0||i===index)&&
        <i aria-hidden key={p.date} className="lo-dot" style={{left:p.x+'%',top:p.y+'%'}} data-current={i===index}/>)}
      {labels.map(i=><span key={i} aria-hidden className="lo-x" style={{left:points[i].x+'%'}}>{shortDate(points[i].date)}</span>)}
      {hover===null&&!keyboard?peak>0&&<strong aria-hidden className="lo-high" style={{left:points[peakIndex].x+'%',top:points[peakIndex].y+'%'}}>{peak.toLocaleString('zh-CN')}</strong>:
        <div className="lo-guide" aria-hidden style={{left:selected.x+'%'}}>
          <strong className="lo-tip" data-position={selected.x<21?'start':selected.x>79?'end':'middle'}>{pointText(selected)}</strong>
        </div>}
    </div>
  </div>
}

export function LeadTrend({days,loading,subject='线索'}:{days?:Day[]|null;loading:boolean;subject?:'线索'|'客户'}){
  const [range,setRange]=useState<7|30>(7)
  const title=subject==='客户'?'客户新增趋势':'新增趋势'
  return <section className="lo-panel lo-trend" aria-label={title}>
    <div className="lo-heading">
      <h2 title={subject==='客户'?'按当前可见客户的首次建档日期统计。':'按当前可见企业的首次正式入库日期统计，资料补全不重复计入。'}>{title}</h2>
      <div className="lo-switch" role="group" aria-label="新增趋势周期">
        {([7,30] as const).map(n=><button type="button" key={n} className="lo-period"
          aria-pressed={range===n} onClick={()=>setRange(n)}>{n}天</button>)}
      </div>
    </div>
    {days?.length===30?<TrendPlot key={range} days={days} range={range} subject={subject}/>:<p className="lo-empty" role="status">
      {loading?'正在统计新增'+subject+'…':subject==='客户'?'暂未取得完整建档日期':'暂未取得完整入库日期'}</p>}
  </section>
}
