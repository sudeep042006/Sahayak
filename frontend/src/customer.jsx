import {Waves} from './site'
import React, {useEffect, useRef, useState} from 'react'
import {AudioLines, Clock3, History, MapPin, Mic, PhoneOff, Plus} from 'lucide-react'
import {api, money, statusLabel} from './api'
import {uuid} from './session'

const languages = {
  'bn-IN':['বাংলা',/bengali|bangla|বাংলা/i,'আমি বাংলায় কথা বলব।'],
  'gu-IN':['ગુજરાતી',/gujarati|ગુજરાતી/i,'હું ગુજરાતીમાં બોલીશ.'],
  'kn-IN':['ಕನ್ನಡ',/kannada|ಕನ್ನಡ/i,'ನಾನು ಕನ್ನಡದಲ್ಲಿ ಮಾತನಾಡುತ್ತೇನೆ.'],
  'ml-IN':['മലയാളം',/malayalam|മലയാളം/i,'ഞാൻ മലയാളത്തിൽ സംസാരിക്കാം.'],
  'pa-IN':['ਪੰਜਾਬੀ',/punjabi|ਪੰਜਾਬੀ/i,'ਮੈਂ ਪੰਜਾਬੀ ਵਿੱਚ ਗੱਲ ਕਰਾਂਗੀ।'],
  'te-IN':['తెలుగు',/telugu|తెలుగు/i,'నేను తెలుగులో మాట్లాడతాను.'],
  'od-IN':['ଓଡ଼ିଆ',/odia|oriya|ଓଡ଼ିଆ/i,'ମୁଁ ଓଡ଼ିଆରେ କହିବି।'],
  'en-IN': ['English', /english|इंग्रजी|अंग्रेजी|ஆங்கிலம்/i, 'I’ll speak in English.'],
  'hi-IN': ['हिंदी', /hindi|हिंदी|हिन्दी|இந்தி/i, 'मैं हिंदी में बात करूँगी।'],
  'mr-IN': ['मराठी', /marathi|मराठी|மராத்தி/i, 'मी मराठीत बोलेन.'],
  'ta-IN': ['தமிழ்', /tamil|தமிழ்|तमिल/i, 'நான் தமிழில் பேசுவேன்.'],
}

function readHistory(elderId) {
  try {return JSON.parse(localStorage.getItem('sahayak-calls-' + elderId) || '[]')}
  catch {return []}
}

function Tracking({order, session}) {
  const [data,setData] = useState(null)
  useEffect(() => {
    if (!order || !session) return
    let active = true
    const check = async () => {
      try {
        const result = await api('/tracking/orders/' + order.id + '/customer-position',{session_id:session})
        if (active) setData(result)
      } catch {if (active) setData(null)}
    }
    check()
    const timer = setInterval(check,10000)
    return () => {active = false;clearInterval(timer)}
  },[order?.id,session])
  const point = data?.position
  const map = point && new URLSearchParams({
    bbox:[point.longitude-.008,point.latitude-.006,point.longitude+.008,point.latitude+.006].join(','),
    layer:'mapnik',marker:[point.latitude,point.longitude].join(','),
  })
  return <section className="voice-result"><div className="result-label"><MapPin size={19}/> Delivery tracking</div>
    <h2>{order?.delivery_captain || 'Delivery captain'}</h2>
    <p>{order ? order.order_number + ' · ' + statusLabel(data?.status || order.status) : 'No delivery order found.'}</p>
    {map ? <><iframe title="Captain location on OpenStreetMap" src={'https://www.openstreetmap.org/export/embed.html?' + map} referrerPolicy="no-referrer"/><small>Shared at {new Date(point.updated_at).toLocaleTimeString()}</small></> : <p>{data?.status === 'DELIVERED' ? 'This delivery is complete.' : 'Waiting for a recent location from the captain.'}</p>}
  </section>
}

export function Customer({Brand}) {
  const [profiles,setProfiles] = useState([])
  const [elderId,setElderId] = useState('')
  const [language,setLanguage] = useState('en-IN')
  const [phase,setPhase] = useState('idle')
  const [result,setResult] = useState(null)
  const [error,setError] = useState('')
  const [history,setHistory] = useState([])
  const [showHistory,setShowHistory] = useState(false)
  const [entered,setEntered] = useState(false)
  const current = useRef(null)
  const active = useRef(null)
  const Support = window.SpeechRecognition || window.webkitSpeechRecognition
  const elder = profiles.find(profile => String(profile.id) === elderId)

  useEffect(() => {
    let mounted = true
    api('/users/elders').then(data => {
      if (mounted) {setProfiles(data);setElderId(String(data.find(x=>String(x.id)===sessionStorage.getItem('profile-USER'))?.id ?? data[0]?.id ?? ''))}
    }).catch(err => {if (mounted) setError(err.message)})
    return () => {mounted = false;stop(false)}
  },[])
  useEffect(() => {if (elderId) setHistory(readHistory(elderId))},[elderId])

  function record(call, title) {
    const entries = readHistory(call.elderId)
    const previous = entries.find(x => x.id === call.id)
    const entry = {id:call.id,title:previous?.title || title?.slice(0,60) || 'Voice conversation',language:call.language,time:new Date().toISOString()}
    const next = [entry,...entries.filter(x => x.id !== call.id)].slice(0,30)
    try {localStorage.setItem('sahayak-calls-' + call.elderId,JSON.stringify(next))} catch {}
    setHistory(next)
  }
  function stop(render = true) {
    const call = active.current
    active.current = null
    if (call) {
      clearTimeout(call.timer)
      call.recognition?.abort()
      call.audio?.pause()
      window.speechSynthesis?.cancel()
    }
    if (render) setPhase('idle')
  }
  function speak(call, text, audio) {
    if (active.current !== call) return
    setPhase('speaking')
    let completed = false
    function done() {
      if (completed || active.current !== call) return
      completed = true
      clearTimeout(call.timer)
      call.timer = setTimeout(() => listen(call),450)
    }
    function browserVoice() {
      if (!window.speechSynthesis || !text) {done();return}
      const voice = new SpeechSynthesisUtterance(text)
      voice.lang = call.language
      voice.rate = .88
      voice.onend = voice.onerror = done
      window.speechSynthesis.speak(voice)
    }
    call.timer = setTimeout(() => {
      call.audio?.pause()
      window.speechSynthesis?.cancel()
      done()
    },Math.max(12000,text.length * 110))
    if (!audio) {browserVoice();return}
    const player = new Audio('data:audio/mpeg;base64,' + audio)
    call.audio = player
    player.onended = done
    player.play().catch(() => {if (active.current === call) browserVoice()})
  }

  async function turn(call, transcript) {
    if (active.current !== call) return
    if (/^(end (the )?call|stop listening|goodbye|कॉल बंद करो|कॉल बंद करा|அழைப்பை நிறுத்து)[.!।]?$/i.test(transcript)) {stop();return}
    if (/^(new (conversation|call)|नई बातचीत|नवीन संभाषण|புதிய உரையாடல்)[.!।]?$/i.test(transcript)) {begin(null,call.language);return}
    if (/^(repeat|say that again|फिर से बोलो|पुन्हा सांगा|மீண்டும் சொல்லுங்கள்)[.!।]?$/i.test(transcript) && call.last) {
      speak(call,call.last.readback_text,call.last.audio_base64);return
    }
    const asksForLanguage = /speak|switch|in |बोल|भाषा|பேசு|மொழி/i.test(transcript) || transcript.trim().split(/\s+/).length === 1
    const nextLanguage = asksForLanguage && transcript.length < 95 && Object.entries(languages).find(([,entry]) => entry[1].test(transcript))
    if (nextLanguage) {
      const [code,entry] = nextLanguage
      call.language = code
      setLanguage(code)
      record(call)
      speak(call,entry[2])
      return
    }
    record(call,transcript)
    setPhase('thinking')
    setError('')
    try {
      const response = await api('/voice/turn',{transcript,language:call.language,elder_id:Number(call.elderId),session_id:call.id})
      if (active.current !== call) return
      call.last = response
      if (response.pharmacy_comparison || response.ui_action === 'SHOW_TRACKING' || response.order || response.ui_action === 'HIGHLIGHT_PILLBOX') setResult(response)
      speak(call,response.readback_text,response.audio_base64)
    } catch (err) {
      if (active.current !== call) return
      setError(err.message)
      stop()
    }
  }

  function listen(call) {
    if (active.current !== call) return
    const capture = new Support()
    capture.lang = call.language
    capture.interimResults = false
    capture.maxAlternatives = 1
    let transcript = ''
    let failure = ''
    capture.onresult = event => {transcript = event.results[0][0].transcript.trim()}
    capture.onerror = event => {failure = event.error}
    capture.onend = () => {
      if (active.current !== call) return
      if (transcript) {turn(call,transcript);return}
      if (!failure || failure === 'no-speech') {
        call.timer = setTimeout(() => listen(call),350)
        return
      }
      setError(['not-allowed','service-not-allowed'].includes(failure) ? 'Allow microphone access, then start the voice assistant again.' : 'Speech recognition stopped. Start the assistant again to retry.')
      stop()
    }
    call.recognition = capture
    try {capture.start();setPhase('listening')}
    catch {setError('Could not start the microphone.');stop()}
  }

  function begin(entry, requestedLanguage) {
    if (!elderId || !Support) return
    stop()
    sessionStorage.setItem('profile-USER',elderId)
    setError('')
    setResult(null)
    setEntered(true)
    const call = {id:entry?.id || uuid(),elderId,language:entry?.language || requestedLanguage || language}
    setLanguage(call.language)
    current.current = call
    active.current = call
    listen(call)
  }

  return <div className="voice-app">
    <header className="workspace-head voice-header"><Brand/><a href="#/care" className="button quiet ml-auto">My care</a><a className="button quiet" href="#/pharmacy">Pharmacy desk</a></header>
    {!entered ? <main className="welcome-shell"><section className="welcome"><span className="welcome-icon"><AudioLines size={34}/></span>
      <h1>Welcome to Sahayak</h1><p>Pick a demo profile and your speaking language to get started.</p>
      <label className="field">Customer profile<select value={elderId} onChange={event => setElderId(event.target.value)}>{!profiles.length && <option value="">No profile loaded</option>}{profiles.map(profile => <option key={profile.id} value={profile.id}>{profile.name}</option>)}</select></label>
      <label className="field">Speaking language<select value={language} onChange={event => setLanguage(event.target.value)}>{Object.entries(languages).map(([code,[label]]) => <option value={code} key={code}>{label}</option>)}</select></label>
      <button className="button primary" disabled={!elderId || !Support} onClick={() => begin(null)}><Mic size={19}/> Enter voice assistant</button>
      {!Support && <p className="error">This browser does not support speech recognition.</p>}{error && <p role="alert" className="error">{error}</p>}
    </section></main> : <main className="voice-layout">
      <aside className={'call-history '+ (showHistory ? 'is-open' : '')}><button className="button quiet w-full" onClick={() => begin(null)}><Plus size={18}/> New conversation</button>
        <h2><History size={16}/> Conversation history</h2>
        {history.length === 0 && <p>No conversations yet.</p>}
        {history.map(entry => <button className={entry.id === current.current?.id ? 'selected' : ''} key={entry.id} onClick={() => {begin(entry);setShowHistory(false)}}><span>{entry.title}</span><small>{new Date(entry.time).toLocaleDateString()}</small></button>)}
        <div className="history-profile"><strong>{elder?.name}</strong><button onClick={() => {stop();setEntered(false)}}>Switch demo profile</button></div>
      </aside>
      <section className="speaking-room">
        <div className="room-top"><button className="button quiet history-toggle" aria-expanded={showHistory} onClick={() => setShowHistory(value => !value)}><History size={17}/> History</button><span>{languages[language][0]}</span></div>
        <div className="voice-center"><div className="room-wave"><Waves/></div>
          <div className={'sound-bubble '+phase} aria-hidden="true"><div className="bubble-ring"/><div className="bubble-ring"/><div className="bubble-ring"/><div className="bubble-core">{[0,1,2,3,4,5,6].map(index => <i key={index} style={{'--bar':index}}/>)}</div></div>
          <h1 aria-live="polite">{({idle:'Voice assistant',listening:'Listening',thinking:'One moment',speaking:'Sahayak is speaking'})[phase]}</h1>
          <p>{phase === 'idle' ? 'Start speaking to continue.' : 'Ask about your medicines, order a refill, or track your delivery.'}</p>
          <div className="room-controls">{phase === 'idle' ? <button className="button primary" onClick={() => begin(current.current)}><Mic size={19}/> Start listening</button> : <button className="button quiet" onClick={() => stop()}><PhoneOff size={17}/> End conversation</button>}</div>
          {error && <p className="error" role="alert">{error}</p>}
        </div>
        {result?.ui_action === 'SHOW_TRACKING' ? <Tracking key={result.order?.id || 'empty'} order={result.order} session={current.current?.id}/> :
          result?.pharmacy_comparison && ['SHOW_COMPARISON','SHOW_DRAFT'].includes(result.ui_action) ? <section className="voice-result"><div className="result-label">Nearby pharmacy prices</div>{result.pharmacy_comparison.quotes.map(q=><div className="data-row" key={q.pharmacy_id}><strong>{q.pharmacy_name}</strong><span>{q.distance_km} km</span><b>{money.format(q.total_inr)}</b></div>)}</section> : result?.ui_action === 'HIGHLIGHT_PILLBOX' ? <section className="voice-result"><div className="result-label"><Clock3 size={18}/> Home medicine box</div><p>{result.readback_text}</p></section> :
          result?.order && <section className="voice-result"><div className="result-label">Order {result.order.order_number}</div><h2>{statusLabel(result.order.status)}</h2>
          {result.order.items.map(item => <p key={item.id}>{item.medicine_name} × {item.quantity}</p>)}<strong>{money.format(result.order.total_amount_inr)}</strong>{result.location_address && <p>{result.location_address}</p>}</section>}
      </section>
    </main>}
  </div>
}
