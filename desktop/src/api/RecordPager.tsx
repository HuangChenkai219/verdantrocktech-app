import {ChevronLeft,ChevronRight} from 'lucide-react'

export function PageBar({count,index,size,go}:{count?:number;index:number;size:number;go:(n:number)=>void}){
  const pages=count==null?0:Math.ceil(count/size)
  return <footer className="ops-pager">
    <span>{count==null?'正在核对记录…':count?('第 '+(index*size+1)+'–'+Math.min(count,(index+1)*size)+' 条，共 '+count.toLocaleString('zh-CN')+' 条'):'共 0 条'}</span>
    <div>
      <button className="icon-btn" aria-label="上一页" disabled={index<1} onClick={()=>go(index-1)}><ChevronLeft size={15}/></button>
      {pages>1?<select aria-label="跳转页码" value={index} onChange={e=>go(Number(e.target.value))}>
        {Array.from({length:pages},(_,i)=><option value={i} key={i}>{i+1} / {pages}</option>)}
      </select>:<span>{pages?'1 / 1':'—'}</span>}
      <button className="icon-btn" aria-label="下一页" disabled={index+1>=pages} onClick={()=>go(index+1)}><ChevronRight size={15}/></button>
    </div>
  </footer>
}
