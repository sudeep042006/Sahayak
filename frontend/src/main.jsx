import React, {useEffect, useState} from 'react'
import {createRoot} from 'react-dom/client'
import {Activity, ArrowRight, AudioLines, Box, Headphones, LayoutGrid, Mic, ShieldCheck, Store} from 'lucide-react'
import {Customer} from './customer'
import {Pharmacy} from './pharmacy'
import {Captain} from './captain'
import './style.css'

export function Brand() {
  return <a className="brand" href="#/" aria-label="Sahayak home"><span className="brand-mark"><AudioLines size={22}/></span>Sahayak</a>
}

function Landing() {
  return <div className="landing">
    <header className="site-head wrap"><Brand/><nav aria-label="Main navigation"><a href="#/customer">Customer app</a><a href="#/pharmacy">Pharmacy desk</a></nav><a className="button quiet" href="#/pharmacy"><Store size={17}/> Pharmacy desk <ArrowRight size={15}/></a></header>
    <main className="wrap">
      <section className="hero">
        <div className="hero-copy"><p className="eyebrow"><span/> VOICE-FIRST PHARMACY</p><h1>Your medicines.<br/><em>Just a conversation<br className="desktop-break"/> away.</em></h1><p className="intro">Find medicines, compare local pharmacy prices, and request a refill by speaking in English, हिंदी, or मराठी.</p>
        <div className="actions"><a className="button primary" href="#/customer"><Mic size={19}/> Open voice assistant <ArrowRight size={17}/></a><a className="button quiet" href="#/pharmacy"><LayoutGrid size={17}/> Pharmacy desk</a></div></div>
        <div className="hero-art">
          <div className="orbit orbit-one"/><div className="orbit orbit-two"/>
          <div className="art-photo"><img src="/static/images/sushila-avatar.jpg" alt="Sushila, a Sahayak customer" onError={event => {event.currentTarget.hidden = true}}/><div className="art-fallback" aria-hidden="true"><Headphones size={78}/></div></div>
          <div className="art-mic"><Mic size={27}/></div>
          <div className="art-card"><span className="tile-icon"><AudioLines size={23}/></span><div><strong>Speak in your language</strong><small>English · हिंदी · मराठी</small></div></div>
        </div>
      </section>
      <section className="features" aria-label="How Sahayak works">
        {[[Headphones,'Voice assistance','Speak or type your medicine request.'],[ShieldCheck,'Pharmacy review','Review the details before placing an order.'],[Box,'Refills made simpler','See your usual medicines and recent orders.']].map(([Icon,title,body]) => <article key={title}><span className="tile-icon"><Icon size={22}/></span><div><h2>{title}</h2><p>{body}</p></div></article>)}
      </section>
    </main>
    <footer className="wrap site-foot"><span>© {new Date().getFullYear()} Sahayak</span><span><Activity size={15}/> Built around your local pharmacy</span></footer>
  </div>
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
  return <Landing/>
}

createRoot(document.getElementById('root')).render(<App/>)
