import {useState} from 'react'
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
  return <div className="crm-events">
    {tab==='sites'&&<>
      {sites.map(s=><div key={s.id} className="crm-base-card">
        <strong>{s.name}</strong><span>{data.contacts.filter(c=>c.site_id===s.id).length} 位联系人 · {demands.filter(d=>d.site_id===s.id).length} 项需求</span>
        <p>{s.address||'暂未登记基地地址'}</p>
        {data.contacts.filter(c=>c.site_id===s.id).map((c,i)=><small key={c.id||i}>{c.name} · {c.role||c.title||'联系人'}{c.primary?' · 主要联系人':''}</small>)}
        {demands.filter(d=>d.site_id===s.id).map((d,i)=><small key={i}>{d.product}{d.quantity!=null?' · '+d.quantity+' '+d.unit:''}</small>)}
        <div className="crm-inline">
          {allow&&canRecord(data)&&<>
            <button className="btn btn--text" onClick={()=>edit({action:'visit',customer:customer.id,site:s.id})}>安排拜访</button>
            <button className="btn btn--text" onClick={()=>edit({action:'note',customer:customer.id,site:s.id})}>记录跟进</button>
          </>}
        </div>
        {s.address&&<VisitActions customerId={customer.id} siteId={s.id}/>}
      </div>)}
      {!sites.length&&<p className="lo-empty">暂未登记生产基地</p>}
    </>}
    {tab==='contacts'&&<>
      {data.contacts.map(c=><div key={c.id}>
        <strong>{c.name} {c.primary&&<Tag tone="primary">主要联系人</Tag>}</strong><span>{siteName(c.site_id)}</span>
        <p>{[c.title,c.role].filter(Boolean).join(' · ')}</p>
        {c.phone&&<small>电话　{c.phone}</small>}{c.wechat&&<small>微信　{c.wechat}</small>}
        {c.email&&<small>邮箱　{c.email}</small>}
      </div>)}
      {!data.contacts.length&&<p className="lo-empty">暂未登记联系人</p>}
    </>}
    {tab==='demands'&&<>
      {demands.map((d,i)=><div key={i}><strong>{d.product}</strong><span>{siteName(d.site_id)}</span>
        {d.scenario&&<p>{d.scenario}</p>}
        <small>预计用量 · {d.quantity==null?'待了解':d.quantity+' '+(d.unit||'')}</small>
        {d.notes&&<p>{d.notes}</p>}</div>)}
      {!demands.length&&<p className="lo-empty">暂未登记产品需求</p>}
    </>}
  </div>
}

export function CustomerTimeline({customer,history=false,edit,canChange}:{
  customer:Customer;history?:boolean;edit:(editor:Editor)=>void;canChange:boolean
}){
  const [site,setSite]=useState('')
  const page=useAgenda(history?'history':'pending',{
    country_code:customer.value.country_code,customer_id:customer.id,site_id:site||undefined
  },history?20:4)
  const items=page.data?.items
  return <section className="crm-customer-agenda" aria-label={history?'历史跟进':'下一步计划'}>
    <div className="crm-inline">
      <strong>{history?'跟进历史':'下一步计划'} · {page.data?.total??'未知'}</strong>
      {!!customer.value.sites?.length&&<select className="select" aria-label="筛选基地" value={site} onChange={e=>setSite(e.target.value)}>
        <option value="">全部基地</option>{customer.value.sites.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}
      </select>}
    </div>
    <ErrorNotice error={page.error}/>
    {page.loading&&<p>正在核对计划…</p>}
    {items?.map(row=><ActivityCard key={row.id} row={row} edit={edit} canChange={canChange}/>)}
    {items&&!items.length&&<p className="crm-help">{history?'还没有沟通或拜访记录。':'暂无待办。可以直接安排下次跟进或拜访。'}</p>}
    {(page.offset>0||page.data?.next_offset!=null)&&<AgendaFooter page={page}/>}
  </section>
}
