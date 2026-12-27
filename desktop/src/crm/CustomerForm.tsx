import {useState} from 'react'
import {Plus,Trash2} from 'lucide-react'
import {Tabs} from '../components/ui/Tabs'
import {Field,OwnerSelect,countryNames,label,type Contact,type CustomerValue,type Demand,type Employee,type Site} from './components'

const products=['超级粉煤灰','超级掺合料','管桩免压蒸掺合料']
const roles=['技术负责人','采购负责人','生产负责人','试验室负责人','决策人','业务对接人']
const industries=['商品与工程混凝土','管桩与离心制品','预制构件与混凝土制品','水泥与胶凝材料','砂浆与水泥基建材','专项工程应用']
const bases=['客户直接提供','现场拜访取得','业务往来取得','公司已有合法业务资料','其他独立获准资料']
function Values({id,values}:{id:string;values:string[]}){
  return <datalist id={id}>{values.map(v=><option key={v} value={v}/>)}</datalist>
}

// Editing an empty section starts the same local draft as its Add button.
export function appendCustomerItem(v:CustomerValue,section:'sites'|'contacts'|'demands'):CustomerValue{
  if(section==='sites')return {...v,sites:[...(v.sites??[]),{id:crypto.randomUUID(),name:'',address:''}]}
  if(section==='contacts')return {...v,contacts:[...v.contacts,{name:'',email:'',title:'',phone:'',site_id:null}]}
  return {...v,demands:[...(v.demands??[]),{product:'',site_id:null,quantity:null,unit:'',scenario:'',notes:''}]}
}

export function checkCustomer(v:CustomerValue){
  if(!v.name.trim())return '请填写企业名称。'
  if(!v.owner_id)return '请选择负责人。'
  if(!v.independent_basis?.trim())return '请在基本资料中注明可保存的独立资料来源。'
  const sites=v.sites||[]
  if(sites.some(s=>!s.name.trim()))return '请补全生产基地名称。'
  if(new Set(sites.map(s=>s.name.trim().toLocaleLowerCase())).size!==sites.length)return '同一客户的生产基地名称不能重复。'
  if(v.contacts.some(c=>!c.name.trim()))return '请填写联系人姓名，或移除空白联系人。'
  for(const d of v.demands||[]){
    if(!d.product.trim())return '请填写感兴趣的产品，或移除空白需求。'
    if(d.quantity!=null&&(!/^\d{1,12}(\.\d{1,6})?$/.test(d.quantity)))return '预计用量应为非负数，最多 6 位小数。未知时可以留空。'
  }
  return ''
}

export function SiteSelect({sites,value,onChange,title='所属基地'}:{
  sites:Site[];value?:string|null;onChange:(id:string|null)=>void;title?:string
}){
  return <Field title={title}><select className="select" value={value||''} aria-label={title}
    onChange={e=>onChange(e.target.value||null)}>
    <option value="">企业整体</option>{sites.map((s,i)=><option key={s.id} value={s.id}>{s.name||'基地 '+(i+1)}</option>)}
  </select></Field>
}

export function CustomerForm({value:v,onChange,employees,edit=false,initialTab='basic',markets}:{
  value:CustomerValue;onChange:(v:CustomerValue)=>void;employees:Employee[];edit?:boolean;initialTab?:string;markets?:string[]
}){
  const [tab,setTab]=useState(initialTab)
  const sites=v.sites||[],contacts=v.contacts,demands=v.demands||[]
  const update=(patch:Partial<CustomerValue>)=>onChange({...v,...patch})
  const locked=(field:string)=>v.provenance?.source_fields?.includes(field)
  const editSite=(i:number,patch:Partial<Site>)=>update({sites:sites.map((s,j)=>i===j?{...s,...patch}:s)})
  function editContact(i:number,patch:Partial<Contact>){
    const current={...contacts[i],...patch}
    update({contacts:contacts.map((c,j)=>j===i?current:
      current.primary&&(c.site_id||null)===(current.site_id||null)?{...c,primary:false}:c)})
  }
  const editDemand=(i:number,patch:Partial<Demand>)=>update({demands:demands.map((d,j)=>i===j?{...d,...patch}:d)})
  function input(key:'name'|'registration_id'|'address'|'industry'|'website',title:string,max:number,placeholder='',list?:string){
    return <Field title={title}><input className="input" aria-label={title} placeholder={placeholder} list={list}
      readOnly={locked(key)} maxLength={max} value={v[key]} onChange={e=>update({[key]:e.target.value,
        ...(['name','registration_id'].includes(key)?{different_entity_confirmed:false}:{})})}/></Field>
  }
  return <div className="crm-editor">
    <Tabs items={[{key:'basic',label:'基本资料'},{key:'sites',label:'生产基地 '+sites.length},
      {key:'contacts',label:'联系人 '+contacts.length},{key:'demands',label:'产品需求 '+demands.length}]}
      activeKey={tab} onChange={setTab}/>
    {tab==='basic'&&<>
      <div className="crm-form-grid">
        <div className="crm-wide">{input('name','企业名称',300,'填写法人企业全称')}</div>
        <Field title="国家或地区">{!edit&&markets?.length?
          <select className="select" aria-label="客户国家或地区" value={v.country_code} onChange={e=>{
            const country_code=e.target.value
            const valid=employees.some(p=>p.id===v.owner_id&&p.countries.includes(country_code))
            update({country_code,owner_id:valid?v.owner_id:'',different_entity_confirmed:false})
          }}>
            {markets.map(cc=><option key={cc} value={cc}>{countryNames[cc]||cc}</option>)}
          </select>:<input className="input" readOnly value={countryNames[v.country_code]||v.country_code}/>}</Field>
        {input('registration_id',v.country_code==='CN'?'统一社会信用代码':'企业登记号',80,'未知可留空')}
        {input('industry','业务类型',150,'选择或填写','crm-industries')}
        <Field title="客户状态"><select aria-label="客户状态" className="select" value={v.status}
          onChange={e=>update({status:e.target.value})}>{['prospect','active','inactive'].map(k=><option key={k} value={k}>{label(k)}</option>)}</select></Field>
        <Field title="负责人"><OwnerSelect value={v.owner_id} onChange={owner_id=>update({owner_id})} employees={employees} country={v.country_code}/></Field>
        {input('website','企业网站',500)}
        <div className="crm-wide">{input('address','企业地址',1000,'生产地址可分别登记在各基地')}</div>
        <div className="crm-wide"><Field title="独立资料来源"><input aria-label="独立资料来源" className="input" list="crm-bases"
          placeholder="例如客户直接提供、现场拜访取得" maxLength={300} value={v.independent_basis||''}
          onChange={e=>update({independent_basis:e.target.value})}/></Field></div>
        <div className="crm-wide"><Field title="备注"><textarea aria-label="客户备注" className="input" rows={3} value={v.notes}
          maxLength={5000} onChange={e=>update({notes:e.target.value})}/></Field></div>
      </div>
      <p className="crm-help">{edit&&v.provenance?.kind==='lead_projection'?'线索带入的字段由原来源控制，受限资料不能改填为独立资料。':'仅录入独立取得且有权保存的资料。未联系、用量未知也可建立潜在客户。'}</p>
      <Values id="crm-bases" values={bases}/><Values id="crm-industries" values={industries}/>
    </>}
    {tab==='sites'&&<>
      <p className="crm-help">同一法人只建一份档案。每个基地可单独关联联系人、产品需求和拜访计划。</p>
      {sites.map((s,i)=>{
        const used=[...contacts,...demands].some(r=>r.site_id===s.id)
        return <section className="crm-section" key={s.id} aria-label={'生产基地 '+(i+1)}>
          <header><strong>基地 {i+1}</strong>
            <button type="button" className="btn btn--text" disabled={used} title={used?'请先调整关联的联系人或需求':'移除基地'}
              onClick={()=>update({sites:sites.filter(x=>x!==s)})}><Trash2 size={14}/>移除</button></header>
          <Field title="基地名称"><input className="input" aria-label="基地名称" maxLength={300} value={s.name}
            onChange={e=>editSite(i,{name:e.target.value})}/></Field>
          <Field title="基地地址"><input className="input" aria-label="基地地址" maxLength={1000} value={s.address}
            onChange={e=>editSite(i,{address:e.target.value})}/></Field>
        </section>
      })}
      <button className="btn crm-add" disabled={sites.length>=100} onClick={()=>onChange(appendCustomerItem(v,'sites'))}><Plus size={16}/>添加基地</button>
    </>}
    {tab==='contacts'&&<>
      {contacts.map((c,i)=><section className="crm-section" key={c.id||i} aria-label={'联系人 '+(i+1)}>
        <header><strong>联系人 {i+1}</strong><button type="button" className="btn btn--text" onClick={()=>update({contacts:contacts.filter((_,j)=>i!==j)})}><Trash2 size={14}/>移除</button></header>
        <div className="crm-form-grid">
          <Field title="姓名"><input aria-label="联系人姓名" className="input" value={c.name} maxLength={300} onChange={e=>editContact(i,{name:e.target.value})}/></Field>
          <SiteSelect sites={sites} value={c.site_id} onChange={site_id=>editContact(i,{site_id})}/>
          {([['title','职位',150],['role','业务角色',150],['phone','电话',80],['wechat','微信',120],['email','邮箱',254]] as const).map(([key,title,max])=>
            <Field title={title} key={key}><input aria-label={title} className="input" maxLength={max} value={c[key]||''}
              list={key==='role'?'crm-roles':undefined} onChange={e=>editContact(i,{[key]:e.target.value})}/></Field>)}
          <label className="crm-check"><input type="checkbox" checked={!!c.primary}
            onChange={e=>editContact(i,{primary:e.target.checked})}/>主要联系人</label>
        </div>
      </section>)}
      <Values id="crm-roles" values={roles}/>
      <button className="btn crm-add" disabled={contacts.length>=50}
        onClick={()=>onChange(appendCustomerItem(v,'contacts'))}><Plus size={16}/>添加联系人</button>
      <p className="crm-help">企业整体和各基地均可分别指定一位主要联系人。</p>
    </>}
    {tab==='demands'&&<>
      {demands.map((d,i)=><section className="crm-section" key={i} aria-label={'产品需求 '+(i+1)}>
        <header><strong>需求 {i+1}</strong><button className="btn btn--text" onClick={()=>update({demands:demands.filter((_,j)=>i!==j)})}><Trash2 size={14}/>移除</button></header>
        <div className="crm-form-grid">
          <Field title="感兴趣的产品"><input aria-label="感兴趣的产品" className="input" list="crm-products" maxLength={300} value={d.product}
            placeholder="选择或直接填写新产品" onChange={e=>editDemand(i,{product:e.target.value})}/></Field>
          <SiteSelect sites={sites} value={d.site_id} onChange={site_id=>editDemand(i,{site_id})}/>
          <div className="crm-wide"><Field title="使用场景"><input aria-label="使用场景" className="input" value={d.scenario} maxLength={300} onChange={e=>editDemand(i,{scenario:e.target.value})}/></Field></div>
          <Field title="预计用量"><input aria-label="预计用量" inputMode="decimal" placeholder="未知可留空" className="input"
            value={d.quantity??''} onChange={e=>editDemand(i,{quantity:e.target.value||null})}/></Field>
          <Field title="单位"><input aria-label="用量单位" className="input" value={d.unit} list="crm-units" maxLength={40}
            onChange={e=>editDemand(i,{unit:e.target.value})}/></Field>
          <div className="crm-wide"><Field title="需求说明"><textarea aria-label="需求说明" className="input" rows={2} value={d.notes} maxLength={1000} onChange={e=>editDemand(i,{notes:e.target.value})}/></Field></div>
        </div>
      </section>)}
      <Values id="crm-products" values={products}/><Values id="crm-units" values={['吨/月','吨/年','吨','千克/立方米']}/>
      <button className="btn crm-add" disabled={demands.length>=200}
        onClick={()=>onChange(appendCustomerItem(v,'demands'))}><Plus size={16}/>添加产品需求</button>
    </>}
  </div>
}
