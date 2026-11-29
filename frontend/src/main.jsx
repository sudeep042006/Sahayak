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
  useEffect(() => {
    const change = () => {setPage(location.hash); window.scrollTo(0,0)}
    window.addEventListener('hashchange',change)
    return () => window.removeEventListener('hashchange',change)
  },[])
  useEffect(() => {
    document.title = page === '#/customer' ? 'Voice assistant · Sahayak' : page === '#/pharmacy' ? 'Pharmacy desk · Sahayak' : 'Sahayak · Medicine made simpler'
  },[page])
  const captain = /^#\/captain\/([A-Za-z0-9_-]{43})$/.exec(page)
  if (captain) return <Captain Brand={Brand} token={captain[1]}/>
  if (page === '#/customer') return <Customer Brand={Brand}/>
  if (page === '#/pharmacy') return <Pharmacy Brand={Brand}/>
  if (page === '#/care') return <Care Brand={Brand}/>
  if (page === '#/login' || page === '#/signup') return <Access key={page} Brand={Brand} signup={page === '#/signup'}/>
  return <Site Brand={Brand}/>
}

createRoot(document.getElementById('root')).render(<App/>)
