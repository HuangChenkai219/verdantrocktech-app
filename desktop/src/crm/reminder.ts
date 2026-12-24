// Inputs are local wall times from datetime-local. Persist the explicit instant on submit.
export function moveReminder(original:string, reminder:string, changed:string){
  if(!original||!reminder||!changed)return ''
  const lead=Date.parse(original)-Date.parse(reminder)
  const next=Date.parse(changed)
  if(!Number.isFinite(lead)||lead<0||!Number.isFinite(next))return ''
  const alarm=new Date(next-lead)
  return new Date(alarm.getTime()-alarm.getTimezoneOffset()*60000).toISOString().slice(0,16)
}
