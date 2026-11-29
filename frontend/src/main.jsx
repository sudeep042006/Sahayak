import React, {useEffect, useState} from 'react'
import {createRoot} from 'react-dom/client'
import {Activity, ArrowRight, AudioLines, Box, Headphones, LayoutGrid, Mic, ShieldCheck, Store} from 'lucide-react'
import {Customer} from './customer'
import {Pharmacy} from './pharmacy'
import {Captain} from './captain'
import {Site,Access} from './site'
import {Care} from './workspaces'
import './style.css'
import './workspace.css'

export function Brand() {
  return <a className="brand" href="#/" aria-label="Sahayak home"><span className="brand-mark"><AudioLines size={22}/></span>Sahayak</a>
}

function App() {
  const [page,setPage] = useState(location.hash)
  const [session,setSession] = useState(undefined)
  const [failure,setFailure] = useState('')
  useEffect(()=>{
    let live=true
    async function sync(){try{const r=await fetch('/api/session',{cache:'no-store'});if(!r.ok)throw Error();const value=await r.json();if(live){setSession(value);setFailure('')}}catch{if(live)setFailure('Could not connect to Sahayak.')}}
    sync()
    window.addEventListener('session-change',sync)
    window.addEventListener('focus',sync)
    return ()=>{live=false;window.removeEventListener('session-change',sync);window.removeEventListener('focus',sync)}
  },[])
  useEffect(()=>{if(!session)return;const t=setTimeout(()=>setSession(null),Math.max(0,Date.parse(session.expires)-Date.now()));return()=>clearTimeout(t)},[session])
  useEffect(() => {
    const change = () => {setPage(location.hash); window.scrollTo(0,0)}
    window.addEventListener('hashchange',change)
    return () => window.removeEventListener('hashchange',change)
  },[])
  useEffect(() => {
    document.title = page === '#/customer' ? 'Voice assistant · Sahayak' : page === '#/pharmacy' ? 'Pharmacy desk · Sahayak' : 'Sahayak · Medicine made simpler'
  },[page])
  useEffect(()=>{
    if(!session || page.startsWith('#/captain/'))return
    const allowed=session.role==='USER'?['#/customer','#/care']:['#/pharmacy']
    if(!allowed.includes(page)){window.history.replaceState(null,'',allowed[0]);setPage(allowed[0])}
  },[page,session])
  const captain = /^#\/captain\/([A-Za-z0-9_-]{43})$/.exec(page)
  if (captain) return <Captain Brand={Brand} token={captain[1]}/>
  if(failure)return <main className="welcome-shell"><button onClick={()=>location.reload()}>{failure} Retry</button></main>
  if(session===undefined)return <main className="welcome-shell">Opening workspace…</main>
  if(session){
    sessionStorage.setItem('profile-'+session.role,String(session.profile_id))
    if(session.role==='PHARMACY')return <Pharmacy Brand={Brand}/>
    return page==='#/care'?<Care Brand={Brand}/>:<Customer Brand={Brand}/>
  }
  if(page && page!=='#/'){
    const role=page.includes('pharmacy')?'PHARMACY':'USER'
    return <Access key={page} role={role} Brand={Brand} signup={page.includes('signup')||page.includes('register')}/>
  }
  return <Site Brand={Brand}/>
}

createRoot(document.getElementById('root')).render(<App/>)
