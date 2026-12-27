import {useEffect,useState} from 'react'
import {ListChecks,RotateCcw,Trash2,UserRoundCheck,X} from 'lucide-react'
import {Drawer} from '../components/ui/Drawer'
import {Modal} from '../components/ui/Modal'
import {Table} from '../components/ui/Table'
import {ErrorNotice,useConnection} from '../api/connection'
import {useCrmFlow,useCrmRead,type CrmPage,type CrmRecord} from './client'
import {countryNames,ownerLabel,type Customer,type Employee} from './components'
import {PageFooter,when} from './presentation'
import {useForeground} from '../layouts/page-activity'

type Target=CrmRecord<{name:string;country_code:string;owner_id:string;recycled_at?:string}>
type Action='recycle'|'restore'|'assign'
const labels={recycle:'删除客户',restore:'恢复客户',assign:'分配负责人'}
const rowKey=(r:Target)=>r.id+':'+r.revision

export function useCustomerBatch(allowed:boolean,items:Customer[],employees:Employee[],scope:string){
  const {session}=useConnection()
  const {flow,locked,state}=useCrmFlow()
  const active=useForeground()
  const [mode,enable]=useState(false)
  const [feedback,notify]=useState('')
  useEffect(()=>{
    if(!feedback)return
    const timer=window.setTimeout(()=>notify(''),5500)
    return ()=>window.clearTimeout(timer)
  },[feedback])
  const [bin,open]=useState(false)
  const [keys,select]=useState<string[]>([])
  const [offset,page]=useState(0)
  const [action,review]=useState<Action>()
  const [owner,setOwner]=useState('')
  const [pending,sending]=useState(false)
  const trash=useCrmRead<CrmPage<Target>>(bin&&allowed?{operation:'recycle_bin',country_code:'ALL',offset}:null)
  const rows:Target[]=bin?trash.data?.items??[]:items
  const targets=rows.filter(r=>keys.includes(rowKey(r)))
  const valid=targets.length>0&&targets.length===keys.length
  const choices=employees.filter(e=>targets.every(r=>e.countries.includes(r.value.country_code)))
  function clear(){select([]);review(undefined);setOwner('')}
  function cancel(){if(!pending){clear();open(false);enable(false);page(0)}}
  useEffect(()=>{clear()},[scope,offset,state.completed])
  useEffect(()=>{if(!allowed||!active)cancel()},[allowed,active])
  useEffect(()=>{
    if(action&&!valid&&!pending)clear()
    if(bin&&offset&&trash.data?.total!=null&&offset>=trash.data.total)page(0)
  },[action,valid,pending,bin,offset,trash.data?.total])
  const selected=mode&&allowed
  const tableProps=selected?{selectable:true,selectedKeys:keys,onSelectionChange:select,rowKey}:{}
  const controls=allowed&&<>
    <button className="btn" type="button" disabled={locked||!items.length&&!mode} aria-pressed={mode}
      onClick={()=>{clear();enable(!mode)}}><ListChecks size={15}/>{mode?'退出批量':'批量管理'}</button>
    <button className="btn" type="button" disabled={locked} onClick={()=>{clear();enable(false);page(0);open(true)}}><Trash2 size={15}/>回收站</button>
  </>
  const line=(restore:boolean)=><div className="customer-batch-bar">
    <strong>已选 {targets.length} 家</strong><small>仅当前页</small>
    <span className="toolbar__spacer"/>
    {restore?<button className="btn btn--sm" disabled={locked||!valid} onClick={()=>review('restore')}>
        <RotateCcw size={14}/>恢复客户</button>:<>
      <button className="btn btn--sm" disabled={!valid||locked||!choices.length} onClick={()=>review('assign')}>
        <UserRoundCheck size={14}/>分配负责人</button>
      <button className="btn btn--sm batch-remove" disabled={!valid||locked} onClick={()=>review('recycle')}>
        <Trash2 size={14}/>删除客户</button>
    </>}
    <button type="button" className="icon-btn" disabled={!keys.length||pending} aria-label="取消选择" onClick={clear}><X size={15}/></button>
  </div>
  const confirm=async()=>{
    if(!allowed||locked||!action||!valid||pending)return
    if(action==='assign'&&!choices.some(e=>e.id===owner))return
    notify('');sending(true)
    const operation_id=crypto.randomUUID()
    await flow.submit({operation:'customer_batch',operation_id,body:{
      action,items:targets.map(({id,revision})=>({id,revision})),confirmed:true,
      ...(action==='assign'?{owner_id:owner}:{})
    }})
    sending(false)
    const receipt=flow.state.receipt as {operation_id?:string;value?:{count?:number}}|null
    if(!flow.state.error&&receipt?.operation_id===operation_id){
      notify(action==='assign'?'已更新 '+receipt.value?.count+' 家客户的负责人':
        (action==='restore'?'已恢复 ':'已移至回收站 ')+targets.length+' 家客户')
      clear()
      if(bin)trash.refresh()
      else enable(false)
    }else if(!flow.state.pending){
      clear()
      notify('本次批量操作未完成，请刷新档案后重新选择。')
    }else review(undefined)
  }
  const notice=feedback&&<div role="status" className="customer-batch-bar">{feedback}
    <span className="toolbar__spacer"/><button className="icon-btn" aria-label="关闭批量操作提示" onClick={()=>notify('')}><X size={14}/></button>
  </div>
  const dialogs=allowed&&<>
    <Drawer open={bin} title="客户回收站" width={700} onClose={cancel}>
      <div className="customer-bin">
        <p>回收站汇总全部授权国家。恢复后，原档案、跟进、提醒和线索关联会重新显示。</p>
        <ErrorNotice error={trash.error}/>
        {notice}
        {line(true)}
        <Table<Target> selectable selectedKeys={keys} onSelectionChange={select} data={trash.data?.items||[]} rowKey={rowKey}
          columns={[
            {key:'name',title:'企业名称',render:r=>r.value.name},
            {key:'country',title:'国家或地区',render:r=>countryNames[r.value.country_code]||r.value.country_code},
            {key:'date',title:'删除时间',render:r=>when(r.value.recycled_at)}
          ]} emptyTitle={trash.loading?'正在读取…':trash.error?'回收站暂不可用':'回收站为空'} emptyDesc="删除的客户可以在这里恢复。"/>
        <PageFooter page={trash.data} offset={offset} setOffset={page}/>
      </div>
    </Drawer>
    {action&&valid&&<Modal open title={labels[action]+' · '+targets.length+' 家'} focusCancel danger={action==='recycle'}
      confirmText={action==='recycle'?'移入回收站':action==='restore'?'确认恢复':'确认分配'}
      onClose={()=>{if(!pending){review(undefined);setOwner('')}}}
      onConfirm={!locked&&!pending&&(action!=='assign'||choices.some(e=>e.id===owner))?()=>void confirm():undefined}>
      <div className="customer-batch-confirm">
        {action==='assign'&&<label>新负责人<select aria-label="新负责人" className="select" value={owner} onChange={e=>setOwner(e.target.value)}>
          <option value="">请选择负责人</option>
          {choices.map(e=><option key={e.id} value={e.id}>{ownerLabel(e,session?.employee_id)}</option>)}
        </select></label>}
        <p>{action==='recycle'?'移入回收站后，客户、跟进、提醒和商机会从日常列表隐藏。原线索与历史保留，可在回收站恢复。':
          action==='restore'?'恢复后，档案与原有业务记录重新生效，已到期的提醒可能立即显示。':
          '已选客户的跟进、商机和有效关联将一并转交。'}</p>
        <ul>{targets.map(r=><li key={r.id}><span>{r.value.name}</span><small>{countryNames[r.value.country_code]||r.value.country_code}</small></li>)}</ul>
      </div>
    </Modal>}
  </>
  return {controls,tableProps,bar:selected?line(false):!bin&&notice,dialogs,selected}
}
