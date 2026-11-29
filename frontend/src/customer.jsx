import React, {useEffect, useRef, useState} from 'react'
import {ArrowUp, AudioLines, ClipboardList, Grid2X2, MapPin, Mic, Package, PhoneOff, Plus, RotateCcw, Settings, ShieldCheck} from 'lucide-react'
import {api, money, statusLabel} from './api'

const tabs = [[ClipboardList,'Orders'],[Package,'Medicine box'],[ShieldCheck,'Prescriptions'],[MapPin,'Nearby pharmacies'],[Settings,'Settings']]

export function Customer({Brand}) {
  const [elders,setElders] = useState([])
  const [elderId,setElderId] = useState('')
  const [language,setLanguage] = useState('en-IN')
  const [messages,setMessages] = useState([])
  const [orders,setOrders] = useState([])
  const [pharmacies,setPharmacies] = useState([])
  const [value,setValue] = useState('')
  const [busy,setBusy] = useState(false)
  const [listening,setListening] = useState(false)
  const [active,setActive] = useState(false)
  const [error,setError] = useState('')
  const [order,setOrder] = useState(null)
  const [comparison,setComparison] = useState(null)
  const [locationNeeded,setLocationNeeded] = useState(false)
  const [address,setAddress] = useState('')
  const session = useRef(null)
  const recognition = useRef(null)
  const player = useRef(null)
  const lastReply = useRef(null)
  const sheet = useRef(null)
  const bottom = useRef(null)
  const mounted = useRef(true)
  const [tab,setTab] = useState('Menu')
  const elder = elders.find(item => String(item.id) === elderId)

  useEffect(() => {
    api('/users/elders').then(data => {
      if (!mounted.current) return
      setElders(data)
      setElderId(String(data[0]?.id ?? ''))
      if (!data.length) setError('There are no customer profiles on this server.')
    }).catch(err => setError(err.message))
    return () => {
      mounted.current = false
      recognition.current?.abort()
      player.current?.pause()
      window.speechSynthesis?.cancel()
    }
  },[])
  useEffect(() => {bottom.current?.scrollIntoView({block:'nearest', behavior:'smooth'})},[messages,order])

  function speak(reply, slow = false) {
    player.current?.pause()
    window.speechSynthesis?.cancel()
    if (reply.audio_base64) {
      const audio = new Audio('data:audio/mpeg;base64,' + reply.audio_base64)
      audio.playbackRate = slow ? .85 : 1
      player.current = audio
      audio.play().catch(() => {})
    } else if (window.speechSynthesis && reply.readback_text) {
      const utterance = new SpeechSynthesisUtterance(reply.readback_text)
      utterance.lang = reply.language || language
      utterance.rate = slow ? .75 : reply.tts_pace || .9
      window.speechSynthesis.speak(utterance)
    }
  }

  async function request(work) {
    setBusy(true)
    setError('')
    try {await work()}
    catch (err) {if (mounted.current) setError(err.message)}
    finally {if (mounted.current) setBusy(false)}
  }

  function reset() {
    recognition.current?.abort()
    player.current?.pause()
    window.speechSynthesis?.cancel()
    session.current = null
    lastReply.current = null
    setMessages([])
    setOrder(null)
    setComparison(null)
    setLocationNeeded(false)
    setAddress('')
    setActive(false)
    setError('')
    setValue('')
  }

  function apply(reply) {
    if (!mounted.current) return
    session.current = reply.session_id || session.current
    lastReply.current = reply
    if (reply.readback_text) setMessages(items => [...items,{role:'Sahayak',text:reply.readback_text}])
    if (reply.order) setOrder(reply.order)
    if (reply.pharmacy_comparison) setComparison(reply.pharmacy_comparison)
    setLocationNeeded(reply.ui_action === 'TRIGGER_GPS')
    setAddress(reply.ui_action === 'SHOW_ADDRESS_CONFIRM' ? reply.location_address || 'Use my saved address' : '')
    setActive(!reply.hang_up)
    speak(reply)
  }

  const payload = () => ({elder_id:Number(elderId),language,session_id:session.current ??= crypto.randomUUID()})
  const start = () => request(async () => apply(await api('/voice/greet',payload())))
  function send(text, confirmAddress = false) {
    const transcript = text.trim()
    if (!transcript || !elderId || busy || (address && !confirmAddress)) return
    setValue('')
    setMessages(items => [...items,{role:'You',text:transcript}])
    request(async () => apply(await api('/voice/turn',{...payload(),transcript})))
  }

  function mic() {
    if (listening) {recognition.current?.stop();return}
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
    if (!SpeechRecognition) {setError('Speech recognition is unavailable in this browser. You can type below.');return}
    player.current?.pause()
    window.speechSynthesis?.cancel()
    const speech = new SpeechRecognition()
    speech.lang = language
    speech.onresult = event => setValue(event.results[0][0].transcript)
    speech.onerror = event => {if (event.error !== 'aborted') setError('Could not capture speech. Check microphone access or type below.')}
    speech.onend = () => setListening(false)
    recognition.current = speech
    setError('')
    try {speech.start();setListening(true)}
    catch {setError('Could not start the microphone. You can type below.')}
  }

  function openTab(name) {
    setTab(name)
    if (!sheet.current.open) sheet.current.showModal()
    if ((name === 'Orders' || name === 'Prescriptions') && elderId) {
      setOrders([])
      request(async () => setOrders(await api('/orders?elder_id=' + elderId)))
    }
    if (name === 'Nearby pharmacies') request(async () => setPharmacies(await api('/users/pharmacies')))
  }

  return <div className="workspace">
    <header className="workspace-head"><Brand/><span className="head-label">Customer app</span><a className="button quiet ml-auto" href="#/pharmacy">Pharmacy desk</a></header>
    <main className="workspace-grid">
      <aside className="rail"><button className="button primary w-full" onClick={reset} disabled={busy}><Plus size={18}/> New conversation</button><p className="rail-label">YOUR ACCOUNT</p>
        <label className="field">Customer profile<select disabled={busy || listening} value={elderId} onChange={event => {reset();setElderId(event.target.value)}}>{!elders.length && <option value="">No profile loaded</option>}{elders.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
        {tabs.map(([Icon,name]) => <button className="rail-link" key={name} onClick={() => openTab(name)}><Icon size={18}/>{name}</button>)}
      </aside>
      <section className="voice panel">
        <div className="section-head"><div><p className="eyebrow">CUSTOMER APP</p><h1>Voice assistant</h1></div><button className="button quiet" onClick={() => openTab('Menu')}><Grid2X2 size={18}/> Tools</button></div>
        <div className="voice-stage"><div className={'voice-orb ' + (listening ? 'listening' : '')}><AudioLines size={48}/></div><h2>{listening ? 'Listening…' : busy ? 'One moment…' : active ? 'Conversation open' : 'How can I help?'}</h2><p>{listening ? 'Speak your request clearly.' : 'Ask about a medicine or request a refill.'}</p>
        <div className="voice-controls">
          <button className="button quiet" disabled={!lastReply.current || busy || listening} onClick={() => speak(lastReply.current,true)}><RotateCcw size={17}/> Replay</button>
          <button className="button primary" disabled={!elderId || busy || !!address} onClick={mic}><Mic size={19}/> {listening ? 'Stop listening' : 'Speak'}</button>
          <button className="button quiet" disabled={!elderId || busy || listening} onClick={active ? () => {session.current=null;player.current?.pause();window.speechSynthesis?.cancel();setActive(false);setLocationNeeded(false);setAddress('')} : start}>{active ? <><PhoneOff size={17}/> End</> : 'Start call'}</button>
        </div></div>
        <div className="conversation" aria-label="Conversation" aria-live="polite">
          {messages.map((m,index) => <div key={index} className={'message ' + (m.role === 'You' ? 'user-message' : '')}><strong>{m.role}</strong><p>{m.text}</p></div>)}
          {comparison && <div className="message"><strong>Pharmacy quotes</strong>{comparison.quotes.map(q => <p key={q.pharmacy_id}>{q.pharmacy_name} · {money.format(q.total_inr)}</p>)}</div>}
          {locationNeeded && <button className="button quiet" disabled={busy} onClick={() => request(async () => {
            if (!navigator.geolocation) throw new Error('Location access is unavailable in this browser.')
            const {coords} = await new Promise((resolve,reject) => navigator.geolocation.getCurrentPosition(resolve,() => reject(new Error('Could not access your location.')), {timeout:10000}))
            apply(await api('/voice/location',{...payload(),latitude:coords.latitude,longitude:coords.longitude}))
          })}><MapPin size={17}/> Share location</button>}
          {address && <div className="message"><strong>Delivery address</strong><p>{address}</p><button className="button quiet" disabled={busy || listening} onClick={() => send('Yes',true)}>Confirm address and place order</button></div>}
          {order && <div className="message order-summary"><strong>{order.order_number} · {statusLabel(order.status)}</strong>{order.items.map(item => <p key={item.id}>{item.medicine_name} × {item.quantity}</p>)}<p>Total {money.format(order.total_amount_inr)}</p>
          {!address && !locationNeeded && order.status === 'DRAFT' && order.items.length > 0 && <button className="button primary" disabled={busy || listening} onClick={() => request(async () => setOrder(await api('/orders/' + order.id + '/confirm',{actor_type:'ELDER',actor_id:elderId,confirmed_via_ui:true})))}>Confirm and place order</button>}</div>}
          {error && <p className="error" role="alert">{error}</p>}<div ref={bottom}/>
        </div>
        <form className="composer" onSubmit={event => {event.preventDefault();send(value)}}><input aria-label="Your message" disabled={!!address} placeholder={address ? 'Review the delivery address above' : 'Type your medicine request…'} value={value} onChange={event => setValue(event.target.value)}/><button className="button primary" aria-label="Send message" disabled={!value.trim() || !elderId || busy || listening || !!address}><ArrowUp size={20}/></button></form>
      </section>
    </main>
    <dialog ref={sheet} className="sheet"><div className="section-head"><h2>{tab === 'Menu' ? 'Customer tools' : tab}</h2><button className="button quiet" onClick={() => sheet.current.close()}>Close</button></div>
      {tab === 'Menu' && tabs.map(([Icon,name]) => <button className="rail-link" key={name} onClick={() => openTab(name)}><Icon size={18}/>{name}</button>)}
      {tab === 'Settings' && <label className="field">Conversation language<select disabled={busy || listening} value={language} onChange={event => setLanguage(event.target.value)}><option value="en-IN">English</option><option value="hi-IN">हिंदी</option><option value="mr-IN">मराठी</option></select></label>}
      {tab === 'Medicine box' && (elder?.usual_medicines.length ? elder.usual_medicines.map(m => <div className="sheet-row" key={m.id}><strong>{m.medicine_name}</strong><span>{m.remaining_tablets} remaining</span></div>) : <p>No usual medicines are recorded.</p>)}
      {tab === 'Nearby pharmacies' && pharmacies.map(p => <div className="sheet-row" key={p.id}><div><strong>{p.name}</strong><p>{p.address}</p></div><span>{p.distance_km} km</span></div>)}
      {(tab === 'Orders' || tab === 'Prescriptions') && (() => {
        const list = tab === 'Prescriptions' ? orders.filter(o => o.requires_prescription) : orders
        return list.length ? list.map(o => <div className="sheet-row" key={o.id}><div><strong>{o.order_number}</strong><p>{o.items.map(i => i.medicine_name).join(', ')}</p></div><span>{tab === 'Prescriptions' && o.prescription_verified ? 'Verified' : statusLabel(o.status)}</span></div>) : !busy && <p>No records yet.</p>
      })()}
      {busy && <p role="status">Loading…</p>}{error && <p className="error" role="alert">{error}</p>}
    </dialog>
  </div>
}
