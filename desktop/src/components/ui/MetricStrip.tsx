import {Tag} from './Tag'
import './metric-strip.css'

type Metric={name:string; value:number|string|null|undefined; module?:string; countLoading?:boolean}

export function MetricStrip({label,items}:{label:string;items:readonly Metric[]}){
  return <section className="wb-stats metric-strip" aria-label={label}>
    {items.map(({name,value,module,countLoading})=>
      <div key={name} className="wb-stat" data-workbench-stat={module}>
        <div className="wb-stat__name">
          {name}
          {value==null&&<Tag tone="neutral">{countLoading?'统计中':'未知'}</Tag>}
        </div>
        <div className={'wb-stat__value'+(value==null?' wb-stat__value--pending':'')}>{value??'—'}</div>
      </div>
    )}
  </section>
}
