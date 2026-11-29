import {Prescriptions} from './prescriptions'
import {clearSession} from './session'
import {useRail} from './chrome'
import React,{useEffect,useState} from 'react'
import {api,money,statusLabel} from './api'
import {AudioLines,UserRound,Wallet,HeartPulse,Pill,CalendarDays,Search,ClipboardList} from 'lucide-react'

function Input({label,...props}){return <label className="field">{label}<input required {...props}/></label>}
function Rows({items,render}){return items?.length?items.map((item,i)=><div className="data-row" key={item.id||item.order_id||i}>{render(item)}</div>):<p className="empty">No records yet.</p>}
function Form({children,onSave,label='Save',confirm=false}){
  const [busy,setBusy]=useState(false),[message,setMessage]=useState('')
  return <form className="action-form" onSubmit={async e=>{e.preventDefault();const fields=Object.fromEntries(new FormData(e.currentTarget));if(confirm&&!window.confirm('Approve this change to your records?'))return;setBusy(true);setMessage('');try{await onSave(fields);setMessage('Saved.')}catch(err){setMessage(err.message)}finally{setBusy(false)}}}>{children}<button disabled={busy} className="button dark">{label}</button>{message&&<small role="status">{message}</small>}</form>
}
function useData(endpoint,version){
  const [data,set]=useState(null),[error,fail]=useState('')
  useEffect(()=>{let live=true;set(null);fail('');if(endpoint)api(endpoint).then(r=>{if(live)set(r)}).catch(e=>{if(live)fail(e.message)});return()=>{live=false}},[endpoint,version])
  return [data,error]
}
function Finder({onSelect}){
  const [q,setQ]=useState(''),[results,error]=useData(q.trim()?'/catalog/medicines?q='+encodeURIComponent(q.trim())+'&include_blocked=false':null)
  return <div className="finder"><Input label="Search the medicine catalog" value={q} onChange={e=>setQ(e.target.value)} placeholder="Medicine or generic name"/>{error&&<p>{error}</p>}{q&&<div className="search-list"><Rows items={results?.slice(0,24)} render={m=><button type="button" onClick={()=>{onSelect(m);setQ('')}}><strong>{m.name}</strong><small>{m.generic_name}</small></button>}/></div>}</div>
}
export function Care({Brand}){
  const [small,toggle]=useRail('care')
  const [profiles,profilesError]=useData('/session/roster'),[id,setId]=useState(sessionStorage.getItem('profile-USER')||''),[section,setSection]=useState('Medicine box'),[rev,bump]=useState(0),[picked,pick]=useState(null),[query,search]=useState(''),[alarm,setAlarm]=useState('')
  const selectId=id||String(profiles?.[0]?.id||''),root='/workspace/customer/'+selectId
  const [data,err]=useData(selectId?root:null,rev),[person,pe]=useData(selectId?'/users/elders/'+selectId:null,rev),[orders,oe]=useData(selectId?'/orders?elder_id='+selectId:null,rev)
  const [quotes,qe]=useData(picked?'/catalog/compare?codes='+encodeURIComponent(picked.code):null)
  const save=async(path,body)=>{await api(root+'/'+path,body);bump(v=>v+1)}
  const meds=person?.usual_medicines||[],entries=data?.entries||[],routines=data?.routines||[]
  useEffect(()=>{const tick=()=>{const now=new Date(),time=String(now.getHours()).padStart(2,'0')+':'+String(now.getMinutes()).padStart(2,'0');for(const r of data?.routines||[]){const key='alarm-'+selectId+'-'+r.id+'-'+now.toDateString();if(r.at===time&&!sessionStorage.getItem(key)){sessionStorage.setItem(key,'1');const msg='Medicine reminder: '+(meds.find(m=>m.medicine_code===r.code)?.medicine_name||r.code);setAlarm(msg);if(window.speechSynthesis)window.speechSynthesis.speak(new SpeechSynthesisUtterance(msg))}}};tick();const t=setInterval(tick,12000);return()=>clearInterval(t)},[data,person,selectId])
  const sections=[[Pill,'Medicine box'],[Search,'Nearby prices'],[CalendarDays,'Daily routine'],[HeartPulse,'Health journal'],[ClipboardList,'Orders'],[ClipboardList,'Prescriptions'],[Wallet,'Billing'],[UserRound,'Profile']]
  return <div className={'workspace '+(small?'rail-small':'')}><header className="workspace-head">{toggle}<Brand/><a className="button dark ml-auto" href="/customer/app"><AudioLines size={17}/>Voice room</a><button className="button quiet" onClick={async()=>{await clearSession();location.assign('/customer/login')}}>Sign out</button></header><main className="workspace-grid"><aside className="rail"><b className="rail-title">{person?.name}</b>{sections.map(([I,t])=><button className={'rail-link '+(section===t?'current':'')} key={t} title={t} aria-label={t} onClick={()=>setSection(t)}><I size={17}/>{t}</button>)}</aside><section className="desk"><div className="section-head"><div><small>Customer workspace</small><h1>{section}</h1></div></div>{alarm&&<button onClick={()=>setAlarm('')}>{alarm} · Dismiss</button>}
    {(err||pe||oe||qe||profilesError)&&<p className="error">{err||pe||oe||qe||profilesError}</p>}<div className="panel desk-panel" key={selectId+section}>
    {section==='Prescriptions'&&<Prescriptions id={selectId}/>}
    {section==='Profile'&&person&&<Form onSave={f=>save('profile',f)}>{['name','phone','address'].map(n=><Input key={n} label={n} name={n} defaultValue={person[n]}/>)}</Form>}
    {section==='Health journal'&&<><Form onSave={f=>save('notes',f)}><select name="kind">{['Condition','Chronic disease','Health history'].map(x=><option key={x}>{x}</option>)}</select><Input name="description" label="Your note"/></Form><Rows items={entries} render={e=><><b>{e.kind}</b><span>{e.description}</span><small>{new Date(e.created_at).toLocaleDateString()}</small></>}/></>}
    {['Medicine box','Nearby prices'].includes(section)&&<><Finder onSelect={pick}/>{picked&&<div className="selected-med"><h2>{picked.name}</h2><p>{picked.generic_name}</p>{section==='Nearby prices'?<Rows items={quotes?.quotes} render={q=><><b>{q.pharmacy_name}</b><span>{q.distance_km} km</span><strong>{money.format(q.total_inr)}</strong></>}/>:<Form confirm label="Add to medicine box" onSave={f=>save('medicines',{action:'Add',code:picked.code,quantity:Number(f.quantity),approved:true})}><Input label="Units on hand" name="quantity" type="number" min="1" max="999" defaultValue="1"/></Form>}</div>}</>}
    {section==='Medicine box'&&<><Input label="Filter my medicines" value={query} onChange={e=>search(e.target.value)}/><Rows items={meds.filter(m=>m.medicine_name.toLowerCase().includes(query.toLowerCase()))} render={m=><><div><b>{m.medicine_name}</b><p>{m.remaining_tablets} units left</p></div><Form confirm label="Approve change" onSave={f=>save('medicines',{code:m.medicine_code,quantity:Number(f.quantity),action:f.action,approved:true})}><select name="action"><option>Taken</option><option>Remove</option></select><input aria-label="Units" type="number" min="1" max="999" name="quantity" defaultValue="1" required/></Form></>}/></>}
    {section==='Daily routine'&&<><Form label="Set reminder" onSave={f=>save('routines',{...f,quantity:Number(f.quantity)})}><select aria-label="Medicine" name="code" required>{meds.map(m=><option key={m.id} value={m.medicine_code}>{m.medicine_name}</option>)}</select><Input label="Local time" type="time" name="at"/><Input label="Units in your routine" name="quantity" type="number" min="1" max="99" defaultValue="1"/></Form><Rows items={routines} render={r=><><b>{r.at}</b><span>{meds.find(m=>m.medicine_code===r.code)?.medicine_name}</span><span>{r.quantity} units</span></>}/><h3>Doses recorded</h3><Rows items={entries.filter(e=>e.kind==='Taken')} render={e=><><span>{e.description}</span><small>{new Date(e.created_at).toLocaleString()}</small></>}/></>}
    {section==='Billing'&&<Rows items={data?.receipts} render={r=><><b>Receipt #{r.order_id}</b><span>{r.method}</span><strong>{money.format(r.amount)}</strong></>}/>}
    {section==='Orders'&&<Rows items={orders} render={o=><><b>{o.order_number}</b><span>{statusLabel(o.status)}</span><strong>{money.format(o.total_amount_inr)}</strong></>}/>}
  </div></section></main></div>
}

export function Operations({view,pharmacy,orders}){
  const root='/workspace/pharmacy/'+pharmacy.id,[rev,bump]=useState(0),[data,error]=useData(root,rev),[med,pick]=useState(null),[policies]=useData(view==='Policies'?'/catalog/schedules':null)
  const save=async(path,body)=>{await api(root+'/'+path,body);bump(n=>n+1)}
  return <div className="panel desk-panel">{error&&<p className="error">{error}</p>}
    {['Stock','Procurement'].includes(view)&&<Finder onSelect={pick}/>}
    {view==='Stock'&&med&&<Form key={med.code} label="Update stock" onSave={f=>save('stock',{code:med.code,packs:Number(f.packs),price:Number(f.price)})}><b>{med.name}</b><Input label="Packs on hand" type="number" min="0" name="packs" defaultValue={data?.stock.find(x=>x.code===med.code)?.packs||0}/><Input label="Selling price (₹)" type="number" min=".01" step=".01" name="price"/></Form>}
    {view==='Stock'&&<p>{data?.stock.length||0} stock records at this pharmacy.</p>}
    {view==='Procurement'&&<>{med&&<Form label="Create pre-order" onSave={f=>save('purchases',{code:med.code,packs:Number(f.packs),supplier:f.supplier,auto_approve:!!f.auto})}><b>{med.name}</b><Input label="Supplier" name="supplier"/><Input label="Packs" name="packs" type="number" min="1" defaultValue="1"/><label><input name="auto" type="checkbox"/> Approve automatically</label></Form>}<Rows items={data?.purchases} render={p=><><div><b>{p.supplier}</b><p>{p.code} · {p.packs} packs · {p.status}</p></div>{p.status!=='Received'&&<Form label={p.status==='Pending'?'Approve':'Receive stock'} onSave={()=>save('purchases/'+p.id+'/advance?expected='+p.status,{})}/>}</>}/></>}
    {view==='Payments'&&<Rows items={orders.filter(o=>o.status==='DELIVERED')} render={o=><><b>{o.order_number}</b><span>{money.format(o.total_amount_inr)}</span>{data?.receipts.some(r=>r.order_id===o.id)?<strong>Collected</strong>:<Form label="Record collection" confirm onSave={()=>save('payments/'+o.id,{})}/>}</>}/>}
    {view==='Locations'&&<><Form onSave={f=>save('location',{...f,distance_km:Number(f.distance_km)})}><Input name="address" label="Store address" defaultValue={pharmacy.address}/><Input name="distance_km" label="Demo distance (km)" type="number" min="0" step=".1" defaultValue={pharmacy.distance_km}/></Form></>}
    {view==='Policies'&&<Rows items={policies} render={p=><><b>{p.display_label}</b><p>{p.message_en}</p></>}/>}
  </div>
}
