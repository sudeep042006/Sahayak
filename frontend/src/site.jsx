import React,{useEffect,useState} from 'react'
import {ArrowRight,AudioLines,Mic,Pill,History,CalendarDays,Store,Plus} from 'lucide-react'
import {api} from './api'

export function Waves(){
  return <div className="ribbon" aria-hidden="true">{[0,1,2].map(i=><svg key={i} viewBox="0 0 700 120" preserveAspectRatio="none"><path d="M0 62 Q52 27 108 59 T220 61 T335 56 T450 64 T568 57 T700 60 Q640 91 580 63 T460 60 T350 66 T230 60 T110 64 T0 62Z"/></svg>)}<span><AudioLines size={40}/></span></div>
}

export function Site({Brand}){
  const scroll=id=>document.getElementById(id)?.scrollIntoView({behavior:'smooth'})
  return <div className="public-site"><header className="public-nav"><Brand/><nav>{['Application','Pricing','Releases','Support'].map(n=><button key={n} onClick={()=>scroll(n)}>{n}</button>)}</nav><a className="button dark" href="#/login">Log in <ArrowRight size={15}/></a></header>
    <main><section id="Application" className="mast"><div className="mast-copy"><h1>Healthcare, as simple<br/>as a conversation.</h1><p>Find a medicine nearby, keep track of your daily routine, and speak directly to your pharmacy assistant.</p>
    <div className="actions"><a className="button dark" href="#/customer/login"><Mic size={18}/> Start with Sahayak</a><a className="button quiet" href="#/pharmacy/login"><Store size={18}/> For pharmacies</a></div></div>
    <div className="workspace-preview"><aside><strong><AudioLines/> Sahayak</strong><span><Plus/> New conversation</span>{[[Pill,'My medicines'],[CalendarDays,'Daily routine'],[History,'Order history']].map(([I,t])=><small key={t}><I/>{t}</small>)}</aside><div><Waves/><strong>Voice assistant</strong><p>“Where can I find my medicine?”</p></div></div></section>
    <section id="Pricing" className="site-section"><div><small>PLANS</small><h2>Choose your workspace.</h2></div><div className="plan-grid">{[['Personal','Care for yourself','Medicine box, daily routines, spoken ordering and receipts.','customer'],['Pharmacy','Run your dispensary','Orders, stock, procurement, payments and deliveries.','pharmacy']].map(([title,sub,desc,route])=><article key={title}><small>{title}</small><h3>{sub}</h3><p>{desc}</p><strong>Free demo</strong><a href={'#/'+route}>Open workspace →</a></article>)}</div></section>
    <section id="Releases" className="site-section"><small>RELEASES</small><h2>What’s new in Sahayak</h2>{[['Medicine routines','Set reminders and record doses after confirmation.'],['Nearby pharmacy search','Compare demo prices across three Nagpur pharmacies.'],['Pharmacy operations','Receive purchase orders, track stock and record collections.']].map(([a,b])=><article className="release-row" key={a}><h3>{a}</h3><p>{b}</p></article>)}</section>
    <section id="Support" className="site-section"><small>SUPPORT</small><h2>Help and policies</h2>{[['How do I start?','Choose a demo profile or sign up. Open the voice room and allow microphone access.'],['How do reminders work?','Keep the care workspace open. At the scheduled local time it shows a reminder. Recording a dose requires your approval.'],['What happens when I order?','The assistant reads back your basket before confirmation. Prescription items go to a pharmacist for review.'],['How are payments handled?','The demo records doorstep collections. No online charge is made.'],['What data should I use?','Use fictional records. Login selects a demo profile and provides no account protection.']].map(([a,b])=><details key={a}><summary>{a}</summary><p>{b}</p></details>)}</section></main></div>
}

export function Access({Brand,signup,role}){
  const [rows,setRows]=useState([]),[error,setError]=useState(''),[busy,setBusy]=useState(false)
  useEffect(()=>{let live=true;setRows([]);api('/session/options?role='+role).then(x=>{if(live)setRows(x)}).catch(e=>setError(e.message));return()=>{live=false}},[role])
  async function submit(e){e.preventDefault();const f=Object.fromEntries(new FormData(e.currentTarget));setBusy(true);try{
    let id=f.profile
    if(signup){const r=await api('/users/register',{...f,role});id=r.elder_id||r.pharmacy_id||r.pharmacy?.id}
    await api('/session/login',{role,profile_id:Number(id)});sessionStorage.setItem('profile-'+role,String(id));location.hash=role==='USER'?'#/customer':'#/pharmacy';window.dispatchEvent(new Event('session-change'))
  }catch(e){setError(e.message)}finally{setBusy(false)}}
  return <div><header className="workspace-head"><Brand/></header><main className="welcome-shell"><form onSubmit={submit} className="welcome"><h1>{(role==='USER'?'Customer':'Pharmacy')+(signup?' registration':' sign in')}</h1><p>Use fictional details in this shared demo.</p>{signup?<>{['name','city','address','phone',...(role==='PHARMACY'?['license_number','pharmacist_name','email','registration_number','operating_hours']:['age'])].map(n=><label className="field" key={n}>{n.replaceAll('_',' ')}<input name={n} required type={n==='age'?'number':n==='email'?'email':'text'} min={n==='age'?18:undefined} max={n==='age'?120:undefined} minLength={n==='phone'?6:n==='age'?1:2}/></label>)}</>:<label className="field">Demo profile<select name="profile" required>{rows.map(r=><option key={r.id} value={r.id}>{r.name}</option>)}</select></label>}<button className="button dark" disabled={busy}>{signup?'Create profile':'Enter workspace'}</button><a href={'#/'+(role==='USER'?'customer':'pharmacy')+'/'+(signup?'login':'register')}>{signup?'Use an existing profile':'Create a profile'} →</a>{error&&<p role="alert">{error}</p>}</form></main></div>
}
