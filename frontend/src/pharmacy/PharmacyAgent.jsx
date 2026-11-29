import React, {useCallback, useEffect, useRef, useState} from 'react'
import {AudioLines, Bot, Check, ChevronDown, History, LoaderCircle, Mic, MicOff, Plus, RefreshCw, Send, ShieldCheck, Trash2, Volume2, X} from 'lucide-react'
import {apiGet, apiPost, errorMessage, formatTime, request} from '../api'
import {Button, ConfirmDialog, DemoTag, IconButton, LoadingState, Select} from '../components/ui'
import {publishLocal} from '../transport'

function nowId() { return `m-${Date.now()}-${Math.random().toString(36).slice(2, 7)}` }

/** Pharmacy assistant: text and speech input, live data answers, confirm-before-mutation. */
export function PharmacyAgent({pid, page, open, onClose, onMutated, onNavigate}) {
  const [messages, setMessages] = useState([
    {id: 'welcome', role: 'assistant', text: 'I can read live records in this workspace and prepare changes. I will always show a change for your explicit confirmation before applying it.', at: new Date().toISOString()},
  ])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [listening, setListening] = useState(false)
  const [speechSupported, setSpeechSupported] = useState(true)
  const [mutation, setMutation] = useState(null)
  const [executing, setExecuting] = useState(false)
  const [suggestions, setSuggestions] = useState(['How many orders are waiting?', 'Show low stock batches', 'Pending prescriptions'])
  const [conversations, setConversations] = useState([])
  const [conversationId, setConversationId] = useState(null)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [voiceOutput, setVoiceOutput] = useState(true)
  const recognition = useRef(null)
  const speech = useRef(null)
  const endRef = useRef(null)
  const pageRef = useRef(page)
  pageRef.current = page

  const loadConversations = useCallback(async () => {
    try {
      const rows = await apiGet(`/ops/pharmacies/${pid}/agent-conversations`)
      setConversations(rows || [])
      return rows || []
    } catch { return [] }
  }, [pid])

  useEffect(() => {
    loadConversations().then(rows => {
      const latest = rows[0]
      if (latest?.messages?.length) {
        setConversationId(latest.id)
        setMessages(latest.messages)
      }
    })
  }, [loadConversations])

  useEffect(() => {
    endRef.current?.scrollIntoView({behavior: 'smooth', block: 'end'})
  }, [messages.length, busy])

  const persist = useCallback(async (nextMessages, id) => {
    try {
      const result = await apiPost(`/ops/pharmacies/${pid}/agent-conversations?${id ? `conversation_id=${id}` : ''}`, {
        title: nextMessages.find(item => item.role === 'user')?.text?.slice(0, 60) || 'Pharmacy assistant chat',
        page: pageRef.current,
        messages: nextMessages.slice(-60),
      })
      setConversationId(result.id)
      setConversations(previous => {
        const exists = previous.some(item => item.id === result.id)
        return exists ? previous.map(item => item.id === result.id ? result : item) : [result, ...previous]
      })
    } catch { /* conversation persistence is best-effort */ }
  }, [pid])

  const speak = useCallback(text => {
    if (!voiceOutput || !text || !window.speechSynthesis) return
    try {
      window.speechSynthesis.cancel()
      const utterance = new SpeechSynthesisUtterance(text)
      utterance.lang = 'en-IN'
      utterance.rate = 1
      speech.current = utterance
      window.speechSynthesis.speak(utterance)
    } catch { /* audio output is optional */ }
  }, [voiceOutput])

  const ask = useCallback(async raw => {
    const text = String(raw || '').trim()
    if (!text || busy) return
    const next = [...messages, {id: nowId(), role: 'user', text, at: new Date().toISOString()}]
    setMessages(next)
    setInput('')
    setBusy(true)
    try {
      const result = await apiPost(`/ops/pharmacies/${pid}/agent`, {message: text, page: pageRef.current})
      const assistant = {id: nowId(), role: 'assistant', text: result.reply, intent: result.intent, at: new Date().toISOString(), facts: result.facts}
      const updated = [...next, assistant]
      setMessages(updated)
      setSuggestions(result.suggestions || [])
      setMutation(result.mutation ? {...result.mutation, question: text} : null)
      speak(result.reply)
      persist(updated, conversationId)
      if (result.page && result.page !== pageRef.current && !result.mutation) {
        // Data-only answers can point to a page without navigating automatically.
        setSuggestions(previous => [`Open ${result.page.replaceAll('-', ' ')}`, ...previous])
      }
    } catch (err) {
      const updated = [...next, {id: nowId(), role: 'assistant', text: errorMessage(err), at: new Date().toISOString(), error: true}]
      setMessages(updated)
      persist(updated, conversationId)
    } finally { setBusy(false) }
  }, [busy, conversationId, messages, persist, pid, speak])

  function beginVoice() {
    const Support = window.SpeechRecognition || window.webkitSpeechRecognition
    if (!Support) { setSpeechSupported(false); return }
    if (listening) {
      try { recognition.current?.stop() } catch { /* already stopped */ }
      setListening(false)
      return
    }
    try {
      const capture = new Support()
      capture.lang = 'en-IN'
      capture.interimResults = true
      capture.continuous = false
      capture.onresult = event => {
        let finalText = ''
        for (let index = event.resultIndex; index < event.results.length; index += 1) {
          if (event.results[index].isFinal) finalText += `${event.results[index][0].transcript} `
        }
        if (finalText.trim()) ask(finalText.trim())
      }
      capture.onerror = event => {
        if (event.error === 'not-allowed') setSpeechSupported(false)
        setListening(false)
      }
      capture.onend = () => setListening(false)
      recognition.current = capture
      capture.start()
      setListening(true)
    } catch { setSpeechSupported(false) }
  }

  async function executeMutation() {
    if (!mutation) return
    setExecuting(true)
    try {
      const endpoint = mutation.path.startsWith('/api') ? mutation.path.slice(4) : mutation.path
      const result = await request(endpoint, {
        method: mutation.method || 'POST',
        body: mutation.body,
        idempotencyKey: mutation.id,
      })
      const updated = [...messages, {id: nowId(), role: 'system', text: `${mutation.title} completed after your explicit confirmation.`, at: new Date().toISOString()}]
      setMessages(updated)
      persist(updated, conversationId)
      publishLocal('agent.mutation_confirmed', {message: `${mutation.title} completed.`, id: result?.id}, {role: 'PHARMACIST', pharmacy_id: pid})
      toastChange(`${mutation.title} completed.`)
      setMutation(null)
      onMutated?.()
      speak(`${mutation.title} completed.`)
    } catch (err) {
      toastChange(errorMessage(err), 'error')
    } finally { setExecuting(false) }
  }

  const toastChange = (message, tone) => {
    window.dispatchEvent(new CustomEvent('sahayak:toast', {detail: {message, tone}}))
  }

  async function startNew() {
    setMessages([{id: 'welcome', role: 'assistant', text: 'New conversation. Ask about orders, prescriptions, stock or procurement.', at: new Date().toISOString()}])
    setConversationId(null)
    setSuggestions(['How many orders are waiting?', 'Show low stock batches', 'Pending prescriptions'])
    setHistoryOpen(false)
  }

  if (!open) return null
  return <aside className="pharmacy-agent" aria-label="Pharmacy assistant">
    <div className="agent-head">
      <div className="agent-title"><span className="agent-icon"><Bot size={18}/></span><div><strong>Pharmacy assistant</strong><small>Live records · confirm before changes</small></div></div>
      <div className="agent-head-actions">
        <button aria-label="New conversation" title="New conversation" onClick={startNew}><Plus size={16}/></button>
        <button aria-label="Conversation history" title="Conversation history" onClick={() => {setHistoryOpen(value => !value);loadConversations()}}><History size={16}/></button>
        <IconButton icon={X} label="Close assistant" onClick={onClose}/>
      </div>
    </div>
    {historyOpen && <div className="agent-history"><div className="panel-head"><h3>Recent conversations</h3></div>
      {!conversations.length && <p className="sidebar-empty">No saved conversations yet.</p>}
      {conversations.map(item => <button key={item.id} onClick={() => {setMessages(item.messages || []);setConversationId(item.id);setHistoryOpen(false)}}>
        <span>{item.title}</span><small>{formatTime(item.updated_at)}</small>
      </button>)}
    </div>}
    <div className="agent-messages" aria-live="polite">
      {messages.map(message => <article key={message.id} className={`agent-message role-${message.role} ${message.error ? 'is-error' : ''}`}>
        <div className="agent-message-meta"><strong>{message.role === 'user' ? 'You' : message.role === 'system' ? 'Record update' : 'Assistant'}</strong><time>{formatTime(message.at)}</time></div>
        <p>{message.text}</p>
        {message.intent && <small>Intent: {message.intent.replaceAll('_', ' ').toLowerCase()}</small>}
        {message.facts?.batches?.length > 0 && <div className="fact-chips">{message.facts.batches.slice(0, 4).map((batch, index) => <span key={index}>{batch.code} · {batch.batch || batch.expiry} {batch.qty ? `· ${batch.qty} packs` : ''}</span>)}</div>}
      </article>)}
      {busy && <div className="agent-typing"><LoaderCircle className="spin" size={16}/> Reading live records…</div>}
      <div ref={endRef}/>
    </div>
    <div className="agent-suggestions">{suggestions.slice(0, 4).map(item => <button key={item} onClick={() => {
      if (item.startsWith('Open ')) onNavigate?.(item.slice(5).toLowerCase().replaceAll(' ', '-'))
      else ask(item)
    }}>{item}</button>)}</div>
    <form className="agent-composer" onSubmit={event => {event.preventDefault();ask(input)}}>
      <button type="button" className={`agent-mic ${listening ? 'active' : ''}`} onClick={beginVoice} aria-label={listening ? 'Stop listening' : 'Speak to assistant'} title={speechSupported ? (listening ? 'Stop listening' : 'Speak') : 'Speech recognition unavailable'}>
        {listening ? <MicOff size={18}/> : <Mic size={18}/>}
      </button>
      <input value={input} onChange={event => setInput(event.target.value)} placeholder={speechSupported ? 'Type or speak a request…' : 'Type a request…'} aria-label="Ask the pharmacy assistant"/>
      <Button variant="primary" size="sm" type="submit" disabled={!input.trim() || busy} aria-label="Send message"><Send size={16}/></Button>
    </form>
    <div className="agent-foot"><label className="check-row"><input type="checkbox" checked={voiceOutput} onChange={event => setVoiceOutput(event.target.checked)}/> Speak replies</label><DemoTag label="Demo records"/></div>
    <ConfirmDialog open={Boolean(mutation)} title={mutation?.title || 'Confirm change'} description={mutation?.description}
      details={mutation?.details && <ul className="confirm-list">{mutation.details.map((line, index) => <li key={index}>{line}</li>)}</ul>}
      confirmLabel="Confirm and apply" busy={executing} onClose={() => setMutation(null)} onConfirm={executeMutation}/>
  </aside>
}
