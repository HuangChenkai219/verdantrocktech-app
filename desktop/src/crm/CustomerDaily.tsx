import {useState} from 'react'
import {CalendarClock,MapPin,MessageSquarePlus} from 'lucide-react'
import {RecordFacts} from '../components/ui/RecordCard'
import {ErrorNotice} from '../api/connection'
import {Tag} from '../components/ui/Tag'
import {canRecord,type Customer} from './components'
import {ActivityCard,AgendaFooter,useAgenda,type Editor} from './agenda'
import {VisitActions} from './VisitActions'

export function CustomerSections({customer,tab,edit,allow}:{customer:Customer;tab:string;edit:(v:Editor)=>void;allow:boolean}){
  const data=customer.value
  const sites=data.sites||[]
  const demands=data.demands||[]
  const siteName=(id?:string|null)=>id?sites.find(s=>s.id===id)?.name||'基地待核':'企业整体'
  return <>
    {tab==='sites'&&<>
      {sites.map(s=>{
        const contacts=data.contacts.filter(c=>c.site_id===s.id)
        const needs=demands.filter(d=>d.site_id===s.id)
        return <article key={s.id} className="record-item crm-base-card">
          <header><strong>{s.name}</strong><span>{contacts.length} 位联系人 · {needs.length} 项需求</span></header>
          <RecordFacts rows={[
            ['基地地址',s.address||'暂未登记'],
            contacts.length>0&&['联系人',contacts.map((c,i)=><span key={c.id||i}>{c.name} · {c.role||c.title||'联系人'}{c.primary?' · 主要联系人':''}</span>)],
            needs.length>0&&['产品需求',needs.map((d,i)=><span key={i}>{d.product}{d.quantity!=null?' · '+d.quantity+' '+d.unit:''}</span>)]
          ]}/>
          {s.address&&<VisitActions customerId={customer.id} siteId={s.id}/>}
          {allow&&canRecord(data)&&<div className="record-actions">
            <button className="btn" onClick={()=>edit({action:'visit',customer:customer.id,site:s.id})}><MapPin size={15}/>拜访此基地</button>
            <button className="btn" onClick={()=>edit({action:'note',customer:customer.id,site:s.id})}><MessageSquarePlus size={15}/>记录基地跟进</button>
          </div>}
        </article>
      })}
      {!sites.length&&<p className="lo-empty">暂未登记生产基地</p>}
    </>}
    {tab==='contacts'&&<>
      {data.contacts.map((c,i)=><article key={c.id||i} className="record-item">
        <header><strong>{c.name} {c.primary&&<Tag tone="primary">主要联系人</Tag>}</strong><span>{siteName(c.site_id)}</span></header>
        <RecordFacts rows={[
          ['职位与角色',[c.title,c.role].filter(Boolean).join(' · ')],
          ['电话',c.phone],['微信',c.wechat],['邮箱',c.email]
        ]}/>
      </article>)}
      {!data.contacts.length&&<p className="lo-empty">暂未登记联系人</p>}
    </>}
    {tab==='demands'&&<>
      {demands.map((d,i)=><article key={i} className="record-item">
        <header><strong>{d.product}</strong><span>{siteName(d.site_id)}</span></header>
        <RecordFacts rows={[
          ['应用场景',d.scenario],['预计用量',d.quantity==null?'待了解':d.quantity+' '+(d.unit||'')],['备注',d.notes]
        ]}/>
      </article>)}
      {!demands.length&&<p className="lo-empty">暂未登记产品需求</p>}
    </>}
  </>
}

export function CustomerTimeline({customer,history=false,edit,canChange}:{
  customer:Customer;history?:boolean;edit:(editor:Editor)=>void;canChange:boolean
}){
  const [site,setSite]=useState('')
  const page=useAgenda(history?'history':'pending',{
    country_code:customer.value.country_code,customer_id:customer.id,site_id:site||undefined
  },history?20:4)
  const items=page.data?.items
  return <section className="crm-customer-agenda record-section" aria-label={history?'历史跟进':'下一步计划'}>
    <header>
      <h3><CalendarClock size={16} aria-hidden="true"/>{history?'跟进历史':'下一步计划'} · {page.data?.total??'未知'}</h3>
      {!!customer.value.sites?.length&&<select className="select" aria-label="筛选基地" value={site} onChange={e=>setSite(e.target.value)}>
        <option value="">全部基地</option>{customer.value.sites.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}
      </select>}
    </header>
    <ErrorNotice error={page.error}/>
    {page.loading&&<p>正在核对计划…</p>}
    {items?.map(row=><ActivityCard key={row.id} row={row} edit={edit} canChange={canChange}/>)}
    {items&&!items.length&&<p className="crm-help">{history?'还没有沟通或拜访记录。':'暂无待办。可以直接安排下次跟进或拜访。'}</p>}
    {(page.offset>0||page.data?.next_offset!=null)&&<AgendaFooter page={page}/>}
  </section>
}
