import React,{useEffect,useRef,useState} from 'react'
import {api} from './api'
import {Mic,PanelRight} from 'lucide-react'

export function Advisor({pharmacy,view,navigate}){
  const [open,setOpen]=useState(false),[q,setQ]=useState(''),[rows,setRows]=useState([]),[busy,setBusy]=useState(false),[err,setErr]=useState('')
  const recognition=useRef(null)
  useEffect(()=>()=>recognition.current?.abort(),[])
  async function ask(e){
    e.preventDefault();if(!q.trim()||busy)return;setBusy(true);setErr('')
    try{const reply=await api('/workspace/pharmacy/'+pharmacy.id+'/assistant',{question:q,page:view});setRows(r=>[...r,{q,reply}]);setQ('')}catch(e){setErr(e.message)}finally{setBusy(false)}
  }
  function dictate(){
    const Speech=window.SpeechRecognition||window.webkitSpeechRecognition
    if(!Speech){setErr('Voice dictation is unavailable in this browser.');return}
    recognition.current?.abort();const r=new Speech();recognition.current=r
    r.onresult=e=>setQ(e.results[0][0].transcript);r.onerror=()=>setErr('Check microphone permission and try again.');r.start()
  }
  return <aside className="advisor"><button className="button quiet" aria-expanded={open} onClick={()=>setOpen(!open)}><PanelRight size={17}/> Pharmacy assistant</button>{open&&<section className="panel desk-panel"><h2>Pharmacy assistant</h2>{rows.map(({q,reply},i)=><article key={i}><strong>{q}</strong><p>{reply.message}</p>{reply.items.map(item=><div className="data-row" key={item.label}><span>{item.label}</span><small>{item.detail}</small></div>)}{reply.view&&<button className="button quiet" onClick={()=>navigate(reply.view)}>Open {reply.view}</button>}{reply.view==='Procurement'&&reply.items.map(item=><Reorder key={item.code} item={item} pharmacy={pharmacy}/>)}</article>)}<form onSubmit={ask}><input required aria-label="Ask the pharmacy assistant" placeholder="Ask about stock or orders…" value={q} onChange={e=>setQ(e.target.value)}/><button type="button" aria-label="Dictate question" onClick={dictate}><Mic size={16}/></button><button className="button dark" disabled={busy}>{busy?'Checking…':'Ask'}</button></form>{err&&<p role="alert">{err}</p>}</section>}</aside>
}
function Reorder({item,pharmacy}){
  const [supplier,set]=useState(''),[state,update]=useState('')
  async function save(e){e.preventDefault();if(!window.confirm('Create a pending purchase request for '+item.suggested+' packs of '+item.label+'?'))return;update('Saving');try{await api('/workspace/pharmacy/'+pharmacy.id+'/purchases',{code:item.code,packs:item.suggested,supplier,auto_approve:false});update('Created')}catch(e){update(e.message)}}
  return <form onSubmit={save}><label>{item.label} · {item.suggested} packs<input required minLength={2} aria-label={'Supplier for '+item.label} placeholder="Supplier" value={supplier} onChange={e=>set(e.target.value)}/></label><button className="button quiet" disabled={['Saving','Created'].includes(state)}>Confirm request</button><small>{state}</small></form>
}
