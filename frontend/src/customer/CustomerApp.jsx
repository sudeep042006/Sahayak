import React, {useCallback, useEffect, useMemo, useRef, useState} from 'react'
import {ArrowLeft, ArrowUp, Bell, Check, ChevronDown, CircleHelp, Clock3, Copy, FileText, History, Languages, MapPin, Maximize2, Menu, Mic, MicOff, Minimize2, Moon, PanelRightClose, PanelRightOpen, Paperclip, Pause, Pencil, PhoneOff, Pill, Pin, Play, Plus, RefreshCw, Search, Settings2, ShieldCheck, Sparkles, Square, Sun, Trash2, Truck, UserRound, Volume2, VolumeX, X} from 'lucide-react'
import {apiPost, errorMessage, formatTime, request, statusLabel} from '../api'
import {Button, ConfirmDialog, Field, GlassComposer, GlassDrawer, GlassHeader, GlassPopover, GlassTooltip, IconButton, LanguageSelect, LoadingState, Modal, PreferencesMenu, Select, useAsync, useDebounced, usePopover, useToast} from '../components/ui'
import {Markdown} from '../components/Markdown'
import {VoiceOrb} from '../components/VoiceOrb'
import {LANGUAGES, t} from '../i18n'
import {navigate} from '../router'
import {clearSession, getPrefs, getSession, setPrefs} from '../session'
import {useRealtime, publishLocal} from '../transport'
import {addMessage, conversationPreview, deleteConversation, ensureConversation, getConversation, groupConversations, listConversations, patchConversation} from './conversations'
import {PanelHost} from './panels'
import {useVoiceSession} from './useVoiceSession'

const VOICE_COPY = {
  idle: ['Ready when you are', 'Starts in English and shifts automatically across 11 Indian languages as you speak or type.'],
  connecting: ['Connecting', 'Preparing your private voice session…'],
  listening: ['Listening', 'Ask about medicines, prices, prescriptions, reminders or an order.'],
  speech: ['I heard you', 'Turning your speech into text…'],
  transcribing: ['Transcribing', 'Checking the words I heard…'],
  understanding: ['Understanding', 'Working out what you need…'],
  searching: ['Searching', 'Checking nearby pharmacy records…'],
  executing: ['Preparing an action', 'Reviewing the details before anything changes.'],
  speaking: ['Sahayak is speaking', 'You can speak at any time to interrupt.'],
  interrupted: ['Interrupted', 'Go ahead — I’m listening.'],
  muted: ['Microphone muted', 'Unmute to continue speaking.'],
  paused: ['Conversation paused', 'Resume whenever you are ready.'],
  disconnected: ['Connection interrupted', 'Trying to reconnect the voice service…'],
  error: ['Needs your attention', 'Check the message below, then retry.'],
}

// kept for backward compat (collapsed rail reuses NAV_TOOLS, defined below Sidebar)
const SIDEBAR_TOOLS = []

const NAV_TOOLS = [
  {id: 'orders', label: 'Orders', icon: Truck, panel: {type: 'OrderTrackingPanel', title: 'Order tracking'}},
  {id: 'prescriptions', label: 'Prescriptions', icon: FileText, panel: {type: 'PrescriptionViewer', title: 'Prescriptions'}},
  {id: 'search', label: 'Medicine search', icon: Search, panel: {type: 'MedicineSearchPanel', title: 'Medicine details & nearby prices'}},
  {id: 'box', label: 'Medicine box', icon: Pill, panel: {type: 'MedicineBoxPanel', title: 'Your medicines'}},
  {id: 'reminders', label: 'Reminders', icon: Clock3, panel: {type: 'ReminderPanel', title: 'Medicine reminders'}},
  {id: 'help', label: 'Health & safety', icon: ShieldCheck, action: 'help'},
  {id: 'settings', label: 'Settings', icon: Settings2, action: 'settings'},
]

function Sidebar({conversations, session, activeId, collapsed, width, onToggle, onSelect, onNew, onRename, onDelete, onPin, onOpenTool}) {
  const [search, setSearch] = useState('')
  const [editing, setEditing] = useState(null)
  const [draft, setDraft] = useState('')
  const debounced = useDebounced(search, 200)
  const filtered = conversations.filter(item => `${item.title} ${conversationPreview(item)}`.toLowerCase().includes(debounced.toLowerCase()))
  const groups = groupConversations(filtered, {pinned: t('pinned'), today: t('today'), yesterday: t('yesterday'), previousSeven: t('previousSeven'), older: t('older')})

  if (collapsed) {
    return <aside className="customer-sidebar sidebar-collapsed" aria-label="Sidebar (collapsed)">
      <GlassTooltip label="Expand sidebar"><button className="sidebar-collapse-btn" onClick={onToggle}><Menu size={18}/></button></GlassTooltip>
      <GlassTooltip label="New conversation"><button className="rail-tool" onClick={onNew}><Plus size={17}/></button></GlassTooltip>
      <span className="rail-divider"/>
      {NAV_TOOLS.map(tool => <GlassTooltip key={tool.id} label={tool.label}>
        <button className="rail-tool" aria-label={tool.label} onClick={() => onOpenTool(tool)}><tool.icon size={17}/></button>
      </GlassTooltip>)}
      <span className="rail-divider"/>
      {conversations.slice(0, 5).map(item => <GlassTooltip key={item.id} label={item.title}>
        <button className={`rail-history ${item.id === activeId ? 'active' : ''}`} onClick={() => onSelect(item.id)}>
          {item.pinned ? <Pin size={13}/> : (item.title || 'N')[0].toUpperCase()}
        </button>
      </GlassTooltip>)}
    </aside>
  }

  return <aside className="customer-sidebar sidebar-expanded" style={{width}} aria-label="Conversation workspace">
    {/* Brand header */}
    <div className="sidebar-brand">
      <div className="brand-logo-mark"><Sparkles size={15}/></div>
      <div className="brand-text">
        <span className="brand-name">Sahayak</span>
        <span className="brand-sub">Medicine Assistant</span>
      </div>
      <button className="sidebar-collapse-btn ml-auto" onClick={onToggle} title="Collapse sidebar" aria-label="Collapse sidebar">
        <ChevronDown size={16} style={{transform: 'rotate(90deg)'}}/>
      </button>
    </div>

    {/* New conversation */}
    <div className="sidebar-new-wrap">
      <button className="sidebar-new-btn" onClick={onNew}><Plus size={16}/> New conversation</button>
    </div>

    {/* Primary nav */}
    <nav className="sidebar-nav" aria-label="Navigation">
      {NAV_TOOLS.map(tool => <button key={tool.id} className="sidebar-nav-item" onClick={() => onOpenTool(tool)}>
        <tool.icon size={17} aria-hidden="true"/><span>{tool.label}</span>
      </button>)}
    </nav>

    <div className="sidebar-divider"/>

    {/* Recent conversations label */}
    <div className="sidebar-section-label">Recent conversations</div>

    {/* Search */}
    <label className="sidebar-search"><Search size={14}/><input aria-label="Search conversations" value={search} onChange={e => setSearch(e.target.value)} placeholder="Search…"/></label>

    {/* Conversation list */}
    <div className="sidebar-scroll">
      {!groups.length && <p className="sidebar-empty">{search ? 'No matches.' : 'No conversations yet.'}</p>}
      {groups.map(group => <div className="history-group" key={group.label}>
        {group.items.map(item => <div className={`history-item ${item.id === activeId ? 'active' : ''}`} key={item.id}>
          {editing === item.id
            ? <form className="rename-form" onSubmit={e => {e.preventDefault();onRename(item.id, draft);setEditing(null)}}>
                <input autoFocus value={draft} onChange={e => setDraft(e.target.value)} aria-label="Conversation title"/>
                <button type="submit" aria-label="Save"><Check size={14}/></button>
              </form>
            : <button className="history-open" onClick={() => onSelect(item.id)}>
                <span className="history-title">{item.pinned && <Pin size={11}/>}{item.title || 'New conversation'}</span>
                <time className="history-time">{formatTime(item.updatedAt)}</time>
              </button>}
          <div className="history-actions">
            <button title={item.pinned ? 'Unpin' : 'Pin'} onClick={() => onPin(item.id)}><Pin size={13}/></button>
            <button title="Rename" onClick={() => {setEditing(item.id);setDraft(item.title)}}><Pencil size={13}/></button>
            <button title="Delete" onClick={() => onDelete(item.id)}><Trash2 size={13}/></button>
          </div>
        </div>)}
      </div>)}
    </div>

    {/* Bottom user row */}
    <div className="sidebar-user-row">
      <div className="sidebar-user-avatar">{(session?.name || 'C')[0]}</div>
      <div className="sidebar-user-info">
        <span className="sidebar-user-name">{session?.name || 'Customer'}</span>
        <span className="sidebar-user-status"><i className="online-dot"/>Online</span>
      </div>
      <button className="sidebar-user-more" title="Profile options"><ChevronDown size={15}/></button>
    </div>
  </aside>
}

const STARTERS = [
  {title: 'Search medicines', prompt: 'What paracetamol options do you have in the catalog?', hint: 'Compare generic & brand options'},
  {title: 'Log daily doses', prompt: 'I have taken medicine today', hint: 'Update your home medicine box stock'},
  {title: 'Check medicine box', prompt: 'How many tablets are left in my home medicine box?', hint: 'Inspect remaining counts & low stock'},
  {title: 'Order usual meds', prompt: 'Compare pharmacy prices for my regular medicines', hint: 'Search nearby Nagpur stores'},
]

const QUICK_CHIPS = [
  {icon: '🔍', label: 'Search medicine', prompt: 'Search for a medicine for me'},
  {icon: '🔗', label: 'Check stock & price', prompt: 'Check stock and compare prices at nearby pharmacies'},
  {icon: '📅', label: 'Set reminder', panel: {type: 'ReminderPanel', title: 'Medicine reminders'}},
  {icon: '📄', label: 'Upload prescription', panel: {type: 'PrescriptionViewer', title: 'Prescriptions'}},
]

function Transcript({messages, interim, autoScroll, streaming, onAutoScrollChange, onJump, onQuickPrompt, onReplay, onStopReading, onRetry, onOpenContext, onQuickChip}) {
  const scrollRef = useRef(null)
  const endRef = useRef(null)
  const [copied, setCopied] = useState('')
  const [speakingId, setSpeakingId] = useState('')
  useEffect(() => {
    if (!autoScroll) return undefined
    const frame = requestAnimationFrame(() => {
      const element = scrollRef.current
      if (element) element.scrollTo({top: element.scrollHeight, behavior: 'smooth'})
    })
    return () => cancelAnimationFrame(frame)
  }, [messages.length, interim, streaming, autoScroll])

  async function copy(message) {
    try {
      await navigator.clipboard.writeText(message.text)
      setCopied(message.id)
      setTimeout(() => setCopied(''), 1500)
    } catch { /* clipboard unavailable in this context */ }
  }

  return <div className="transcript-wrap">
    <div className="transcript" ref={scrollRef} onScroll={event => {
      const element = event.currentTarget
      const nearBottom = element.scrollHeight - element.scrollTop - element.clientHeight < 110
      if (nearBottom !== autoScroll) onAutoScrollChange(nearBottom)
    }} aria-live="polite" aria-label="Conversation messages">
      {!messages.length && <div className="chat-welcome">
        {/* Decorative wave blob top-right */}
        <div className="welcome-wave" aria-hidden="true"/>
        <div className="welcome-orb">
          <span className="welcome-orb-inner"><Plus size={28}/></span>
        </div>
        <h1>Sahayak Assistant</h1>
        <p>Your personal medicine assistant — search medicines, check stock &amp; prices, get reminders, and more.</p>
        <div className="welcome-grid">
          {STARTERS.map(item => <button className="welcome-card" key={item.title} onClick={() => onQuickPrompt?.(item.prompt)}>
            <strong>{item.title}</strong>
            <span>{item.hint}</span>
          </button>)}
        </div>
      </div>}
      {messages.map(message => {
        const hasContext = /COMPAR|SEARCH|CATALOG|ORDER|DRAFT|TRACK|PILLBOX|BOX|STOCK|REMINDER|PRESCRIPT/i.test(`${message.intent || ''} ${message.context || ''}`)
        return <article key={message.id} className={`transcript-line role-${message.role} kind-${message.kind || 'normal'}`}>
          {message.role === 'assistant' && <span className="assistant-avatar" aria-hidden="true">S</span>}
          <div className="msg-body">
            <div className="line-meta">
              <strong>{message.role === 'user' ? 'You' : message.role === 'assistant' ? 'Sahayak' : 'Notice'}</strong>
              <div className="line-actions">
                <time>{formatTime(message.at)}</time>
                {message.role === 'assistant' && <>
                  <button type="button" className="msg-action" title="Copy reply" aria-label="Copy reply" onClick={() => copy(message)}>
                    {copied === message.id ? <Check size={13}/> : <Copy size={13}/>}
                  </button>
                  <button type="button" className={`msg-action ${speakingId === message.id ? 'active' : ''}`} title="Read aloud" aria-label="Read aloud" onClick={() => {setSpeakingId(message.id);onReplay?.(message)}}>
                    {speakingId === message.id ? <Square size={12}/> : <Volume2 size={13}/>}
                  </button>
                  {speakingId === message.id && <button type="button" className="msg-action" title="Stop reading" aria-label="Stop reading" onClick={() => {onStopReading?.();setSpeakingId('')}}><Square size={13}/></button>}
                  <button type="button" className="msg-action" title="Retry this turn" aria-label="Retry this turn" onClick={() => onRetry?.(message)}><RefreshCw size={13}/></button>
                  {hasContext && <button type="button" className="msg-action" title="Open related details" aria-label="Open related details" onClick={() => onOpenContext?.(message)}><PanelRightOpen size={13}/></button>}
                </>}
              </div>
            </div>
            <div className="msg-content"><Markdown text={message.text}/></div>
            {message.intent && <small className="intent-pill">{statusLabel(message.intent)}</small>}
          </div>
        </article>
      })}
      {interim && <article className="transcript-line role-user interim"><div className="msg-body"><div className="line-meta"><strong>You</strong><time>now</time></div><div className="msg-content"><Markdown text={interim}/></div></div></article>}
      {streaming && <article className="transcript-line role-assistant thinking" aria-label="Sahayak is working"><span className="assistant-avatar" aria-hidden="true">S</span><div className="msg-body"><div className="line-meta"><strong>Sahayak</strong></div><div className="typing-dots" aria-hidden="true"><i/><i/><i/></div></div></article>}
      <div ref={endRef}/>
    </div>
    {!autoScroll && messages.length > 0 && <button className="jump-latest" onClick={onJump}>Jump to latest</button>}
  </div>
}

function Composer({value, onChange, onSubmit, onStop, busy, voiceActive, muted, onMic, attachments, onAttach, onRemoveAttachment, onQuickChip}) {
  const textarea = useRef(null)
  useEffect(() => {
    const element = textarea.current
    if (!element) return
    element.style.height = '0px'
    element.style.height = `${Math.min(element.scrollHeight, 168)}px`
  }, [value])

  return <div className="composer-dock">
    {/* Quick action chips */}
    <div className="quick-chips" role="toolbar" aria-label="Quick actions">
      {QUICK_CHIPS.map(chip => <button key={chip.label} className="quick-chip" type="button"
        onClick={() => chip.prompt ? onQuickChip?.(chip.prompt) : onQuickChip?.(chip.panel)}>
        <span>{chip.icon}</span>{chip.label}
      </button>)}
    </div>
    <GlassComposer onSubmit={event => {event.preventDefault();onSubmit(value)}}>
      {attachments.length > 0 && <div className="attachment-strip">
        {attachments.map(item => <div className={`attachment-chip ${item.type?.startsWith('image/') ? 'image' : ''}`} key={item.id}>
          {item.type?.startsWith('image/') ? <img src={item.url} alt={item.name}/> : <FileText size={16}/>}
          <span>{item.name}</span>
          <button type="button" aria-label={`Remove ${item.name}`} onClick={() => onRemoveAttachment(item.id)}><X size={13}/></button>
        </div>)}
      </div>}
      <div className="composer-main">
        <label className="composer-attach" title="Attach a prescription image">
          <Paperclip size={18}/>
          <span className="sr-only">Attach prescription</span>
          <input type="file" accept="image/png,image/jpeg" multiple onChange={event => {onAttach(event.target.files);event.target.value = ''}}/>
        </label>
        <textarea
          ref={textarea}
          aria-label="Message Sahayak"
          rows={1}
          value={value}
          onChange={event => onChange(event.target.value)}
          onKeyDown={event => {
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault()
              event.currentTarget.form?.requestSubmit()
            }
          }}
          placeholder="Ask Sahayak about medicines, stock, prices, or reminders…"
          disabled={busy}
        />
        <div className="composer-controls">
          <button type="button" className={`composer-mic ${voiceActive ? 'active' : ''}`} onClick={onMic}
            title={voiceActive ? (muted ? 'Unmute mic' : 'Mute mic') : 'Start voice call'} aria-label="Voice toggle">
            {voiceActive && muted ? <MicOff size={17}/> : <Mic size={17}/>}
          </button>
          {busy ? <button type="button" className="composer-send stop" onClick={onStop} title="Stop generating" aria-label="Stop generating"><Square size={15}/></button>
            : <button type="submit" className="composer-send" disabled={!value.trim() && !attachments.length} title="Send message" aria-label="Send message"><ArrowUp size={17}/></button>}
        </div>
      </div>
    </GlassComposer>
  </div>
}

function ProfileMenu({session, onClose}) {
  const [modal, setModal] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [address, setAddress] = useState('')
  const toast = useToast()
  const elder = useAsync(`/users/elders/${session.userId}`)
  useEffect(() => { if (elder.data?.address) setAddress(elder.data.address) }, [elder.data?.address])
  async function saveAddress(event) {
    event.preventDefault()
    setBusy(true); setMessage('')
    try {
      await apiPost(`/workspace/customer/${session.userId}/profile`, {name: elder.data?.name || session.name, phone: elder.data?.phone || '', address})
      setMessage('Address saved.')
      toast('Address saved on your profile.')
    } catch (err) { setMessage(errorMessage(err)) }
    finally { setBusy(false) }
  }
  const items = [
    ['Profile', UserRound, () => setModal('profile')],
    ['Address management', MapPin, () => setModal('address')],
    ['Language preferences', Languages, () => setModal('language')],
    ['Accessibility settings', Settings2, () => setModal('accessibility')],
    ['Privacy preferences', ShieldCheck, () => setModal('privacy')],
  ]
  return <>
    <GlassPopover className="profile-menu" role="menu">
    <div className="profile-menu-head"><span>{(session.name || 'C')[0]}</span><div><strong>{session.name}</strong><small>Customer · demo session</small></div></div>
    {items.map(([label, Icon, action]) => <button key={label} onClick={action}><Icon size={16}/>{label}<ChevronDown size={13} className="chevron-right"/></button>)}
    <button className="menu-logout" onClick={async () => {await clearSession();navigate('/customer/login', {replace: true});onClose()}}>Log out <ArrowLeft size={15}/></button>
    </GlassPopover>
    <Modal open={modal === 'profile'} title="Your profile" onClose={() => setModal('')}>
      <dl className="detail-grid"><div><dt>Name</dt><dd>{elder.data?.name || session.name}</dd></div><div><dt>Phone</dt><dd>{elder.data?.phone || '—'}</dd></div><div><dt>Age</dt><dd>{elder.data?.age ?? '—'}</dd></div><div><dt>Preferred language</dt><dd>{LANGUAGES.find(l => l.code === session.language)?.label || session.language}</dd></div></dl>
      <p className="fine-print">Prototype profile — edit through the address form or ask Sahayak.</p>
    </Modal>
    <Modal open={modal === 'address'} title="Delivery address" onClose={() => setModal('')}>
      <form onSubmit={saveAddress}><Field label="Saved address"><textarea rows={3} value={address} onChange={event => setAddress(event.target.value)} required/></Field>
        {message && <p className="inline-note">{message}</p>}<Button variant="primary" disabled={busy} type="submit">Save address</Button></form>
    </Modal>
    <Modal open={modal === 'language'} title="Language preferences" onClose={() => setModal('')}>
      <Field label="Interface and voice language"><Select value={getPrefs().language} onChange={event => setPrefs({language: event.target.value})} options={LANGUAGES.map(l => ({value: l.code, label: l.label}))}/></Field>
      <p className="fine-print">Sahayak starts in English and supports interactive conversation across all 11 Sarvam AI languages.</p>
    </Modal>
    <Modal open={modal === 'accessibility'} title="Accessibility settings" onClose={() => setModal('')}><PreferencesMenu onClose={() => setModal('')}/></Modal>
    <Modal open={modal === 'privacy'} title="Privacy preferences" onClose={() => setModal('')}><PrivacyPanel onClose={() => setModal('')}/></Modal>
  </>
}

function PrivacyPanel({onClose}) {
  const [confirm, setConfirm] = useState(false)
  const toast = useToast()
  return <>
    <div className="privacy-rows">
      <div><strong>Microphone</strong><p>Permission is requested only when you start a voice session. Ending a session stops microphone capture immediately.</p></div>
      <div><strong>Conversation deletion</strong><p>Conversation history is stored in this browser. You can clear it below.</p></div>
    </div>
    <Button variant="danger" onClick={() => setConfirm(true)}><Trash2 size={15}/> Delete all conversations</Button>
    <ConfirmDialog open={confirm} title="Delete all conversations?" description="This cannot be undone. Orders and prescriptions already recorded with the pharmacy remain."
      danger confirmLabel="Delete everything" onClose={() => setConfirm(false)} onConfirm={() => {
        listConversations().forEach(item => deleteConversation(item.id))
        setConfirm(false); onClose(); toast('Conversations deleted from this device.')
      }}/>
  </>
}

export function CustomerApp({conversationId}) {
  const session = getSession()
  const [conversations, setConversations] = useState(listConversations)
  const [activeId, setActiveId] = useState(() => conversationId || sessionStorage.getItem('sahayak:active-conversation') || '')
  const [started, setStarted] = useState(false)
  const [prefs, setLocalPrefs] = useState(getPrefs())
  const [panel, setPanel] = useState(null)
  const [panelHistory, setPanelHistory] = useState([])
  const [panelIndex, setPanelIndex] = useState(-1)
  const [panelMinimized, setPanelMinimized] = useState(false)
  const [pending, setPending] = useState(null)
  const [pendingBusy, setPendingBusy] = useState(false)
  const [autoScroll, setAutoScroll] = useState(true)
  const [deleteId, setDeleteId] = useState(null)
  const [notifications, setNotifications] = useState([])
  const [mobileSidebar, setMobileSidebar] = useState(false)
  const [mobilePanel, setMobilePanel] = useState(false)
  const [sidebarWidth, setSidebarWidth] = useState(() => Number(localStorage.getItem('sahayak:sidebar-width')) || 268)
  const [locationStatus, setLocationStatus] = useState('')
  const [boxRevision, setBoxRevision] = useState(0)
  const [textPrompt, setTextPrompt] = useState('')
  const [textBusy, setTextBusy] = useState(false)
  const [attachments, setAttachments] = useState([])
  const [voiceImmersive, setVoiceImmersive] = useState(false)
  const [voiceStartedAt, setVoiceStartedAt] = useState(null)
  const [helpOpen, setHelpOpen] = useState(false)
  const [immersiveNow, setImmersiveNow] = useState(Date.now())
  const toast = useToast()
  const profile = usePopover()
  const notificationsPopover = usePopover()
  const stageRef = useRef(null)
  const audioCacheRef = useRef(new Map())
  const lastPanelRef = useRef(null)

  useEffect(() => {
    const update = () => setConversations(listConversations())
    window.addEventListener('sahayak:conversations', update)
    return () => window.removeEventListener('sahayak:conversations', update)
  }, [])
  useEffect(() => {
    if (!conversations.length) {
      const id = crypto.randomUUID()
      ensureConversation(id, 'New conversation', session?.language || 'en-IN')
      setActiveId(id)
    } else if (!activeId || !conversations.some(item => item.id === activeId)) {
      setActiveId(conversations[0].id)
    }
  }, [conversations, activeId])
  useEffect(() => {
    if (activeId) sessionStorage.setItem('sahayak:active-conversation', activeId)
  }, [activeId])
  useEffect(() => {
    setTextPrompt(activeId ? (sessionStorage.getItem(`sahayak:composer:${activeId}`) || '') : '')
    setAttachments(current => {
      current.forEach(item => { if (item.url) URL.revokeObjectURL(item.url) })
      return []
    })
  }, [activeId])
  useEffect(() => {
    if (!activeId) return
    sessionStorage.setItem(`sahayak:composer:${activeId}`, textPrompt)
  }, [textPrompt, activeId])
  useEffect(() => {
    if (!voiceImmersive || !voiceStartedAt) return undefined
    const timer = setInterval(() => setImmersiveNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [voiceImmersive, voiceStartedAt])
  useEffect(() => {
    if (conversationId && conversationId !== activeId) {
      ensureConversation(conversationId, 'New conversation', getPrefs().language)
      setActiveId(conversationId)
      setStarted(false)
      setVoiceImmersive(false)
      setPanel(null)
    }
  }, [conversationId])
  useEffect(() => {
    document.title = 'Customer voice workspace · Sahayak'
    setLocalPrefs(getPrefs())
  }, [])

  const active = conversations.find(item => item.id === activeId) || null
  const messages = active?.messages || []

  const addTranscript = useCallback(message => {
    if (!activeId) return
    const {audioBase64, ...persistable} = message
    if (audioBase64 && persistable.text) {
      audioCacheRef.current.set(persistable.text, {audioBase64, language: persistable.language})
    }
    addMessage(activeId, persistable)
    if (persistable.role === 'user' || persistable.role === 'assistant') {
      const title = persistable.role === 'user' && persistable.text.length > 3 ? persistable.text.slice(0, 60) : undefined
      const current = getConversation(activeId)
      if (current && (!current.title || current.title === 'New conversation') && title) patchConversation(activeId, {title})
    }
  }, [activeId])

  const setPanelResult = useCallback((next, {remember = true} = {}) => {
    if (!next) { setPanel(null); return }
    lastPanelRef.current = next
    setPanel(next)
    setPanelMinimized(false)
    setMobilePanel(typeof window !== 'undefined' && window.matchMedia('(max-width: 960px)').matches)
    if (remember) {
      setPanelHistory(history => [...history.slice(0, 99), next])
      setPanelIndex(history => history + 1)
    }
  }, [])

  const onUiAction = useCallback(action => {
    if (action.type === 'VOICE_RESULT') {
      const result = action.result
      if (result.intent === 'BOX_UPDATED' || result.intent === 'BOX_DEPLETED' || result.ui_action === 'HIGHLIGHT_PILLBOX') {
        setBoxRevision(v => v + 1)
      }
      if (result.intent === 'CART_CLEARED') {
        setPending(null)
        setPanel(null)
      } else if (result.ui_action === 'OPEN_SEARCH') {
        setPanelResult({type: 'MedicineSearchPanel', title: 'Medicine details & nearby prices', payload: {query: result.search_query || ''}})
      } else if (result.ui_action === 'OPEN_REMINDERS') {
        setPanelResult({type: 'ReminderPanel', title: 'Medicine reminders'})
      } else if (result.ui_action === 'OPEN_PRESCRIPTIONS') {
        setPanelResult({type: 'PrescriptionViewer', title: 'Prescriptions'})
      } else if (result.ui_action === 'OPEN_FAMILY') {
        setPanelResult({type: 'FamilySharingPanel', title: 'Family connectivity'})
      } else if (result.ui_action === 'SHOW_COMPARISON' && result.pharmacy_comparison) {
        const code = result.pharmacy_comparison.quotes?.[0]?.items?.[0]?.medicine_code || result.matched_medicines?.[0]
        setPanelResult({type: 'MedicineSearchPanel', title: 'Medicine details & nearby prices', payload: {code, query: result.search_query}})
      } else if (result.ui_action === 'SHOW_DRAFT' || result.ui_action === 'SHOW_ADDRESS_CONFIRM' || result.requires_ui_confirmation) {
        if (result.order?.status === 'DRAFT') {
          const idempotencyKey = sessionStorage.getItem(`sahayak:idem:${result.order.id}`) || crypto.randomUUID()
          sessionStorage.setItem(`sahayak:idem:${result.order.id}`, idempotencyKey)
          setPending({orderId: result.order.id, actionId: crypto.randomUUID(), idempotencyKey, expiresAt: new Date(Date.now() + 120000).toISOString()})
          setPanelResult({type: 'OrderPreviewPanel', title: 'Review your order', payload: {order: result.order}})
        } else if (result.order) {
          setPanelResult({type: 'OrderTrackingPanel', title: 'Order tracking', payload: {orderId: result.order.id}})
        }
      } else if (result.ui_action === 'HIGHLIGHT_PILLBOX' || result.intent === 'PILLBOX_CHECK') {
        setPanelResult({type: 'MedicineBoxPanel', title: 'Your medicines'})
      } else if (result.ui_action === 'SHOW_TRACKING') {
        setPanelResult({type: 'OrderTrackingPanel', title: 'Order tracking', payload: {orderId: result.order?.id}})
      } else if (result.ui_action === 'BLOCKED_SCHEDULE_X') {
        setPanelResult({type: 'ErrorPanel', title: 'This medicine cannot be ordered', payload: {detail: result.blocked_items?.[0]?.reason || 'Restricted medicine'}})
      } else if (result.ui_action === 'TRIGGER_GPS') {
        requestLocation()
      }
      return
    }
    if (action.type === 'CLOSE_PANEL') { setPanel(null); toast('Panel closed. Say “show again” to reopen it.'); return }
    if (action.type === 'SHOW_AGAIN') {
      const previous = panelHistory[Math.max(0, panelIndex)]
      if (previous) setPanelResult(previous, {remember: false})
      else toast('There is no previous result to show.')
      return
    }
    if (action.type === 'EXPAND_PANEL') { setPrefs({panelSize: 'large'}); setLocalPrefs(getPrefs()); setPanelMinimized(false); return }
    if (action.type === 'PREVIOUS_RESULT') {
      if (panelIndex > 0) {
        setPanelIndex(index => index - 1)
        setPanel(panelHistory[panelIndex - 1])
      } else toast('This is the first result.')
    }
    if (action.type === 'CONFIRM_PENDING') {
      addTranscript({role: 'user', text: action.text, kind: 'command'})
      confirmPendingRef.current?.()
    }
    if (action.type === 'CANCEL_PENDING') {
      addTranscript({role: 'user', text: action.text, kind: 'command'})
      cancelDraftRef.current?.()
    }
  }, [addTranscript, panelHistory, panelIndex, setPanelResult, toast])

  const onLanguageShift = useCallback(nextLang => {
    if (!nextLang || nextLang === getPrefs().language) return
    setPrefs({language: nextLang})
    setLocalPrefs(getPrefs())
    if (activeId) patchConversation(activeId, {language: nextLang})
    const langObj = LANGUAGES.find(l => l.code === nextLang)
    toast(`Shifted conversation to ${langObj?.label || nextLang}`)
  }, [activeId, toast])

  const elderRecord = useAsync(session?.userId ? `/users/elders/${session.userId}` : null)
  const voice = useVoiceSession({conversationId: activeId, elderId: session?.userId, language: prefs.language || 'en-IN', onMessage: addTranscript, onUiAction, onLanguageShift})
  const confirmPendingRef = useRef(null)
  const cancelDraftRef = useRef(null)

  function requestLocation() {
    if (!navigator.geolocation) { setLocationStatus('Location services are unavailable on this device.'); return }
    setLocationStatus('Asking for your location to confirm the delivery address…')
    navigator.geolocation.getCurrentPosition(async position => {
      try {
        const result = await apiPost('/voice/location', {
          session_id: activeId, elder_id: Number(session.userId), language: getPrefs().language,
          latitude: position.coords.latitude, longitude: position.coords.longitude,
        })
        setLocationStatus('')
        addTranscript({role: 'assistant', text: result.readback_text, intent: 'CONFIRM_ADDRESS'})
        onUiAction({type: 'VOICE_RESULT', result})
        voice.speakResponse?.(result)
      } catch (err) { setLocationStatus(errorMessage(err)) }
    }, () => setLocationStatus('Location permission was denied. You can use your saved address instead.'), {enableHighAccuracy: true, timeout: 12000})
  }

  const handleRealtime = useCallback(event => {
    if (event.type === 'box.updated') {
      setBoxRevision(v => v + 1)
    } else if (event.type?.startsWith('ui.panel') || event.type?.startsWith('agent.')) {
      if (event.type === 'ui.panel.close') setPanel(null)
      else if (event.payload?.panel) setPanelResult(event.payload.panel)
      setNotifications(list => [{id: event.at + event.type, text: event.payload?.message || 'Assistant update', at: event.at}, ...list].slice(0, 8))
    } else if (event.type?.startsWith('order.') || event.type === 'prescription.reviewed' || event.type === 'preorder.available') {
      setNotifications(list => [{id: event.at + event.type, text: event.payload?.message || statusLabel(event.type), at: event.at}, ...list].slice(0, 8))
      if (event.payload?.order?.id) setPanelResult({type: 'OrderTrackingPanel', title: 'Order tracking', payload: {orderId: event.payload.order.id}})
    } else if (event.type === 'notification.created') {
      setNotifications(list => [{id: event.at, text: event.payload?.message || 'New notification', at: event.at}, ...list].slice(0, 8))
    }
  }, [setPanelResult])
  const realtimeStatus = useRealtime({role: 'CUSTOMER', conversationId: activeId, elderId: session?.userId, onEvent: handleRealtime})

  async function confirmPending(selectedPaymentMethod) {
    if (!pending || !active) return
    setPendingBusy(true)
    try {
      const paymentMethod = typeof selectedPaymentMethod === 'string' && selectedPaymentMethod
        ? selectedPaymentMethod
        : (panel?.payload?.order?.payment_method || 'CASH_ON_DELIVERY')
      const result = await apiPost(`/orders/${pending.orderId}/confirm`, {
        actor_type: 'ELDER', actor_id: String(session.userId), confirmed_via_ui: true,
        payment_method: paymentMethod,
      }, {idempotencyKey: pending.idempotencyKey})
      publishLocal('order.placed', {message: `${result.order_number} was placed for pharmacist review.`, order: result}, {role: 'PHARMACIST', pharmacy_id: result.pharmacy_id})
      setPanelResult({type: 'OrderTrackingPanel', title: 'Order tracking', payload: {orderId: result.id}})
      setPending(null)
      addTranscript({role: 'assistant', text: `Order ${result.order_number} is placed. The pharmacy will review it now.`})
      toast('Order placed. You can follow it in Order tracking.')
    } catch (err) { toast(errorMessage(err), 'error') }
    finally { setPendingBusy(false) }
  }

  async function cancelDraft() {
    if (!pending) return
    setPending(null)
    setPanel(null)
    addTranscript({role: 'assistant', text: 'The draft was not confirmed. Nothing was placed.'})
  }
  confirmPendingRef.current = confirmPending
  cancelDraftRef.current = cancelDraft

  async function chooseQuote(selection) {
    try {
      const draft = await apiPost('/orders/draft', {
        elder_id: Number(session.userId),
        items: [{medicine_identifier: selection.medicine.code, quantity: 1}],
        notes: `Prepared from pharmacy comparison: ${selection.quote.pharmacy_name}`,
      })
      const idempotencyKey = crypto.randomUUID()
      sessionStorage.setItem(`sahayak:idem:${draft.id}`, idempotencyKey)
      setPending({orderId: draft.id, actionId: crypto.randomUUID(), idempotencyKey, expiresAt: new Date(Date.now() + 120000).toISOString()})
      setPanelResult({type: 'OrderPreviewPanel', title: 'Review your order', payload: {order: draft}})
      addTranscript({role: 'assistant', text: `A draft for ${selection.medicine.name} is ready for your review.`})
    } catch (err) { toast(errorMessage(err), 'error') }
  }

  async function uploadAttachments(files) {
    let uploaded = 0
    for (const item of files) {
      const form = new FormData()
      form.append('file', item.file)
      await request(`/workspace/customer/${session.userId}/prescriptions`, {method: 'POST', body: form})
      uploaded += 1
    }
    if (uploaded) {
      toast(`${uploaded} prescription image${uploaded > 1 ? 's' : ''} uploaded for pharmacist review.`)
      setPanelResult({type: 'PrescriptionViewer', title: 'Prescriptions'})
    }
  }

  async function submitTextTurn(text, files = attachments) {
    const clean = String(text || '').trim()
    if ((!clean && !files.length) || textBusy) return
    setTextBusy(true)
    setTextPrompt('')
    setAttachments([])
    if (!started) setStarted(true)
    try {
      if (clean) await voice.sendTextTurn(clean)
      if (files.length) await uploadAttachments(files)
    } catch (err) { toast(errorMessage(err), 'error') }
    finally { setTextBusy(false) }
  }

  function onAttachFiles(files) {
    const next = Array.from(files || []).filter(file => file.type === 'image/png' || file.type === 'image/jpeg')
    if (!next.length) { toast('Choose a PNG or JPEG prescription image under 3 MB.', 'error'); return }
    setAttachments(current => [...current, ...next.map(file => ({id: crypto.randomUUID(), name: file.name, type: file.type, url: URL.createObjectURL(file), file}))])
  }

  function removeAttachment(id) {
    setAttachments(current => {
      const target = current.find(item => item.id === id)
      if (target?.url) URL.revokeObjectURL(target.url)
      return current.filter(item => item.id !== id)
    })
  }

  function openTool(tool) {
    if (tool.action === 'settings') { profile.setOpen(true); return }
    if (tool.action === 'help') { setHelpOpen(true); return }
    setPanelResult(tool.panel)
  }

  function toggleTheme() {
    const next = prefs.theme === 'dark' ? 'light' : 'dark'
    setPrefs({theme: next})
    setLocalPrefs(getPrefs())
  }

  function togglePanelSize() {
    const next = prefs.panelSize === 'large' ? 'normal' : 'large'
    setPrefs({panelSize: next})
    setLocalPrefs(getPrefs())
  }

  function reopenPanel() {
    const next = panel || lastPanelRef.current
    if (next) setPanelResult(next, {remember: false})
    else setPanelResult(SIDEBAR_TOOLS[0].panel)
  }

  function retryMessage(message) {
    const index = messages.indexOf(message)
    const source = message.role === 'user' ? message.text : [...messages.slice(0, index)].reverse().find(item => item.role === 'user')?.text
    if (source) submitTextTurn(source, [])
  }

  function openContextForMessage(message) {
    const hint = `${message.intent || ''} ${message.context || ''}`.toUpperCase()
    if (/COMPAR|SEARCH|CATALOG/.test(hint)) setPanelResult({type: 'MedicineSearchPanel', title: 'Medicine details & nearby prices'})
    else if (/PILLBOX|BOX|STOCK|INTAKE/.test(hint)) setPanelResult({type: 'MedicineBoxPanel', title: 'Your medicines'})
    else if (/REMINDER/.test(hint)) setPanelResult({type: 'ReminderPanel', title: 'Medicine reminders'})
    else if (/ORDER|DRAFT|TRACK/.test(hint)) setPanelResult({type: 'OrderTrackingPanel', title: 'Order tracking'})
    else setPanelResult({type: 'PrescriptionViewer', title: 'Prescriptions'})
  }

  function startVoice() {
    setStarted(true)
    setVoiceStartedAt(Date.now())
    voice.start()
  }
  function newConversation() {
    voice.end()
    const id = crypto.randomUUID()
    ensureConversation(id, 'New conversation', getPrefs().language)
    setActiveId(id)
    setStarted(false)
    setVoiceImmersive(false)
    setPanel(null)
    setPending(null)
    setMobileSidebar(false)
  }
  function selectConversation(id) {
    voice.end()
    setActiveId(id)
    setStarted(false)
    setVoiceImmersive(false)
    setPanel(null)
    setPending(null)
    setMobileSidebar(false)
  }
  async function confirmDelete() {
    if (!deleteId) return
    voice.end()
    deleteConversation(deleteId)
    setDeleteId(null)
    if (deleteId === activeId) setActiveId('')
    toast('Conversation deleted from this device.')
  }

  const collapsed = prefs.customerSidebarCollapsed
  const copy = VOICE_COPY[voice.phase] || VOICE_COPY.idle
  const workingPhases = new Set(['connecting', 'speech', 'transcribing', 'understanding', 'searching', 'executing'])
  const busy = textBusy || workingPhases.has(voice.phase)
  const panelSize = prefs.panelSize === 'large' ? 460 : 390
  const elapsedSeconds = voiceStartedAt ? Math.max(0, Math.floor((immersiveNow - voiceStartedAt) / 1000)) : 0
  const voiceDuration = `${String(Math.floor(elapsedSeconds / 60)).padStart(2, '0')}:${String(elapsedSeconds % 60).padStart(2, '0')}`
  const panelContext = {
    elderId: session.userId,
    pharmacyId: elderRecord.data?.trusted_pharmacy_id,
    boxRevision,
    pending,
    onChooseQuote: chooseQuote,
    onCancelDraft: cancelDraft,
    onOrderUpdated: updated => setPanelResult({type: 'OrderPreviewPanel', title: 'Review your order', payload: {order: updated}}, {remember: false}),
  }

  return <div className="customer-app" style={{'--sidebar-w': `${sidebarWidth}px`, '--panel-w': `${panelSize}px`}}>
    <GlassHeader className="app-topbar">
      <div className="topbar-left">
        <IconButton icon={Menu} label="Toggle conversation history" className="mobile-only" onClick={() => setMobileSidebar(true)}/>
        <GlassTooltip label={collapsed ? 'Expand history' : 'Collapse history'} className="desktop-only">
          <IconButton icon={Menu} label={collapsed ? 'Expand history' : 'Collapse history'} onClick={() => {const next = !collapsed;setPrefs({customerSidebarCollapsed: next});setLocalPrefs(getPrefs())}}/>
        </GlassTooltip>
        <div className="conversation-heading">
          <span>{active?.title || 'New conversation'}</span>
          <small>{messages.length ? `${messages.length} message${messages.length === 1 ? '' : 's'}` : 'Voice workspace'}</small>
        </div>
      </div>
      <div className="topbar-right">
        <span className={`connection-pill ${realtimeStatus}`} title={`Realtime: ${realtimeStatus}`}>
          <i/>{realtimeStatus === 'online' ? 'Live' : realtimeStatus === 'connecting' ? 'Connecting' : 'Offline'}
        </span>
        {/* Voice call button in topbar */}
        <button className={`topbar-voice-btn ${started ? 'active' : ''}`} onClick={() => started ? voice.toggleMute() : startVoice()}
          title={started ? 'Voice session active' : 'Start voice call'}>
          {started && voice.phase === 'muted' ? <MicOff size={15}/> : <Mic size={15}/>}
          <span>Voice</span>
        </button>
        <GlassTooltip label={prefs.theme === 'dark' ? 'Light appearance' : 'Dark appearance'}>
          <IconButton icon={prefs.theme === 'dark' ? Sun : Moon} label="Toggle appearance" onClick={toggleTheme}/>
        </GlassTooltip>
        <div className="popover-wrap" ref={notificationsPopover.ref}>
          <IconButton icon={Bell} label="Notifications" onClick={() => notificationsPopover.setOpen(v => !v)}/>
          {notifications.length > 0 && <span className="notification-count">{notifications.length}</span>}
          {notificationsPopover.open && <GlassPopover className="notifications-menu">
            <h3>Notifications</h3>
            {!notifications.length && <p className="sidebar-empty">No updates yet.</p>}
            {notifications.map(item => <div key={item.id}><span>{item.text}</span><small>{formatTime(item.at)}</small></div>)}
          </GlassPopover>}
        </div>
        <div className="popover-wrap" ref={profile.ref}>
          <button className="avatar-button" aria-label="Profile menu" onClick={() => profile.setOpen(v => !v)}>{(session?.name || 'C')[0]}</button>
          {profile.open && <ProfileMenu session={session} onClose={() => profile.setOpen(false)}/>}
        </div>
      </div>
    </GlassHeader>

    <div className="customer-layout">
      <div className="desktop-sidebar">
        <Sidebar conversations={conversations} session={session} activeId={activeId} collapsed={collapsed} width={sidebarWidth}
          onToggle={() => {const next = !collapsed;setPrefs({customerSidebarCollapsed: next});setLocalPrefs(getPrefs())}}
          onSelect={selectConversation} onNew={newConversation} onRename={(id, title) => patchConversation(id, {title})}
          onDelete={setDeleteId} onPin={id => patchConversation(id, {pinned: !getConversation(id)?.pinned})} onOpenTool={openTool}/>
        {!collapsed && <div className="sidebar-resizer" role="separator" aria-label="Resize conversation sidebar" onPointerDown={event => {
          const startX = event.clientX
          const startWidth = sidebarWidth
          const move = e => setSidebarWidth(Math.min(380, Math.max(230, startWidth + e.clientX - startX)))
          const up = () => {document.removeEventListener('pointermove', move);document.removeEventListener('pointerup', up);localStorage.setItem('sahayak:sidebar-width', String(sidebarWidth))}
          document.addEventListener('pointermove', move)
          document.addEventListener('pointerup', up)
        }}/>}
      </div>
      {mobileSidebar && <div className="overlay" onClick={() => setMobileSidebar(false)}>
        <GlassDrawer side="left" className="drawer-left" onClick={event => event.stopPropagation()}>
          <IconButton icon={X} label="Close history" className="drawer-close" onClick={() => setMobileSidebar(false)}/>
          <Sidebar conversations={conversations} session={session} activeId={activeId} collapsed={false} width={300}
            onToggle={() => setMobileSidebar(false)} onSelect={selectConversation} onNew={newConversation}
            onRename={(id, title) => patchConversation(id, {title})} onDelete={setDeleteId}
            onPin={id => patchConversation(id, {pinned: !getConversation(id)?.pinned})} onOpenTool={tool => {openTool(tool);setMobileSidebar(false)}}/>
        </GlassDrawer>
      </div>}

      <main className="voice-stage" ref={stageRef}>
        <div className="voice-strip glass-elevated">
          <div className="voice-strip-left">
            <VoiceOrb compact phase={voice.phase} reducedMotion={prefs.reducedMotion} level={voice.micLevel} speakerLevel={voice.speakerLevel}/>
            <div>
              <strong aria-live="polite">{started ? copy[0] : 'Sahayak Assistant'}</strong>
              <small>{started ? copy[1] : 'Text or tap Voice Call anytime — starts in English and shifts across 11 Indian languages'}</small>
            </div>
          </div>
          <div className="voice-strip-actions">
            {started ? <>
              <button className="dock-button" onClick={() => setVoiceImmersive(v => !v)} title={voiceImmersive ? 'Minimize voice view' : 'Open immersive voice view'}>
                {voiceImmersive ? <Minimize2 size={15}/> : <Maximize2 size={15}/>}<span>{voiceImmersive ? 'Minimize' : 'Immersive'}</span>
              </button>
              <label className="dock-control" title="Speaker volume">
                {voice.volume === 0 ? <VolumeX size={16}/> : <Volume2 size={16}/>}
                <input type="range" min="0" max="1" step="0.1" value={voice.volume} onChange={event => voice.setVolume(Number(event.target.value))} aria-label="Speaker volume"/>
              </label>
              <button className={`dock-button ${voice.phase === 'muted' ? 'active' : ''}`} onClick={voice.toggleMute} title={voice.phase === 'muted' ? 'Unmute' : 'Mute'}>
                {voice.phase === 'muted' ? <MicOff size={15}/> : <Mic size={15}/>}<span>{voice.phase === 'muted' ? 'Unmute' : 'Mute'}</span>
              </button>
              <button className={`dock-button ${voice.phase === 'paused' ? 'active' : ''}`} onClick={voice.togglePause} title={voice.phase === 'paused' ? 'Resume' : 'Pause'}>
                {voice.phase === 'paused' ? <Play size={15}/> : <Pause size={15}/>}<span>{voice.phase === 'paused' ? 'Resume' : 'Pause'}</span>
              </button>
              <button className="dock-button danger" onClick={() => {voice.end();setStarted(false);setVoiceImmersive(false);setVoiceStartedAt(null)}} title="End voice call">
                <PhoneOff size={15}/><span>End call</span>
              </button>
            </> : <Button variant="primary" size="sm" onClick={startVoice}><Mic size={15}/> Start voice call</Button>}
          </div>
        </div>
        {(voice.error || locationStatus) && <div className="stage-alerts">
          {voice.error && <div className="voice-error" role="alert"><span>{voice.error}</span><Button size="sm" onClick={startVoice}>Retry</Button></div>}
          {locationStatus && <p className="inline-note" role="status">{locationStatus}</p>}
        </div>}

        <Transcript
          messages={messages}
          interim={voice.interim}
          autoScroll={autoScroll}
          streaming={busy}
          onAutoScrollChange={setAutoScroll}
          onJump={() => setAutoScroll(true)}
          onQuickPrompt={prompt => { if (!busy) submitTextTurn(prompt, []) }}
          onQuickChip={chip => {
            if (typeof chip === 'string') { if (!busy) submitTextTurn(chip, []) }
            else setPanelResult(chip)
          }}
          onReplay={msg => {
            const cached = audioCacheRef.current.get(msg.text)
            voice.speakResponse({readback_text: msg.text, audio_base64: cached?.audioBase64, language: cached?.language || msg.language || prefs.language})
          }}
          onStopReading={() => voice.stopSpeech()}
          onRetry={retryMessage}
          onOpenContext={openContextForMessage}
        />

        <Composer
          value={textPrompt}
          onChange={setTextPrompt}
          onSubmit={submitTextTurn}
          onStop={() => {voice.stop();setTextBusy(false)}}
          busy={busy}
          voiceActive={started}
          muted={voice.phase === 'muted'}
          onMic={() => started ? voice.toggleMute() : startVoice()}
          attachments={attachments}
          onAttach={onAttachFiles}
          onRemoveAttachment={removeAttachment}
          onQuickChip={chip => {
            if (typeof chip === 'string') { if (!busy) submitTextTurn(chip, []) }
            else setPanelResult(chip)
          }}
        />
      </main>

      {panel && !panelMinimized && <aside className="context-panel glass-standard">
        <PanelHost panel={panel} context={panelContext}
          onClose={() => setPanel(null)} onMinimize={() => setPanelMinimized(true)}
          onToggleSize={togglePanelSize} expanded={prefs.panelSize === 'large'}
          onPrefs={prefs} onConfirmPending={confirmPending} pendingBusy={pendingBusy}/>
      </aside>}
      {(panelMinimized || !panel) && <button className="panel-reopen glass-elevated" onClick={reopenPanel} title="Open contextual workspace">
        <PanelRightOpen size={16}/><span>{panelMinimized ? panel.title : 'Details'}</span>
      </button>}
      {panel && mobilePanel && <div className="overlay mobile-panel-overlay" onClick={() => setMobilePanel(false)}>
        <GlassDrawer side="bottom" className="drawer-bottom" onClick={event => event.stopPropagation()}>
          <PanelHost panel={panel} context={panelContext}
            onClose={() => {setPanel(null);setMobilePanel(false)}} onMinimize={() => setMobilePanel(false)}
            onToggleSize={togglePanelSize} expanded={prefs.panelSize === 'large'}
            onConfirmPending={confirmPending} pendingBusy={pendingBusy}/>
        </GlassDrawer>
      </div>}
    </div>

    {voiceImmersive && started && <div className="voice-immersive-overlay" role="dialog" aria-modal="true" aria-label="Immersive voice session">
      <div className="immersive-card glass-elevated">
        <div className="immersive-top">
          <span className="eyebrow"><span/> Live voice session</span>
          <IconButton icon={Minimize2} label="Minimize voice view" onClick={() => setVoiceImmersive(false)}/>
        </div>
        <VoiceOrb phase={voice.phase} immersive reducedMotion={prefs.reducedMotion} showLabel
          level={voice.micLevel} speakerLevel={voice.speakerLevel}/>
        <div className="immersive-status" aria-live="polite">
          <strong>{copy[0]}</strong>
          <p>{voice.interim || messages.at(-1)?.text || copy[1]}</p>
        </div>
        <div className="immersive-meters">
          <label><span>Microphone</span><i><b style={{transform: `scaleX(${Math.max(.04, voice.micLevel)})`}}/></i></label>
          <label><span>Speaker</span><i><b style={{transform: `scaleX(${Math.max(.04, voice.speakerLevel)})`}}/></i></label>
        </div>
        <div className="immersive-timer" aria-label={`Session duration ${voiceDuration}`}>{voiceDuration}</div>
        <div className="immersive-controls">
          <button className={`dock-button ${voice.phase === 'muted' ? 'active' : ''}`} onClick={voice.toggleMute}>
            {voice.phase === 'muted' ? <MicOff size={16}/> : <Mic size={16}/>}<span>{voice.phase === 'muted' ? 'Unmute' : 'Mute'}</span>
          </button>
          <label className="dock-control" title="Speaker volume">
            {voice.volume === 0 ? <VolumeX size={16}/> : <Volume2 size={16}/>}
            <input type="range" min="0" max="1" step="0.1" value={voice.volume} onChange={event => voice.setVolume(Number(event.target.value))} aria-label="Speaker volume"/>
          </label>
          <button className={`dock-button ${voice.phase === 'paused' ? 'active' : ''}`} onClick={voice.togglePause}>
            {voice.phase === 'paused' ? <Play size={16}/> : <Pause size={16}/>}<span>{voice.phase === 'paused' ? 'Resume' : 'Pause'}</span>
          </button>
          <button className="dock-button danger" onClick={() => {voice.end();setStarted(false);setVoiceImmersive(false);setVoiceStartedAt(null)}}>
            <PhoneOff size={16}/><span>End call</span>
          </button>
        </div>
        <small className="fine-print">Minimizing keeps the live session running. End call releases the microphone.</small>
      </div>
    </div>}

    <Modal open={helpOpen} title="Help & safety" onClose={() => setHelpOpen(false)}>
      <div className="privacy-rows">
        <div><strong>What Sahayak can do</strong><p>Search the seeded medicine catalog, compare recorded pharmacy prices, maintain your medicine box, log reminders and prepare orders for explicit confirmation.</p></div>
        <div><strong>Orders always need confirmation</strong><p>Voice can prepare a draft, but only the Review order panel can place it. A payment method is chosen on delivery.</p></div>
        <div><strong>Medical safety</strong><p>Sahayak does not diagnose. For an emergency, contact local emergency services or a qualified clinician.</p></div>
      </div>
      <Button variant="primary" onClick={() => setHelpOpen(false)}>Got it</Button>
    </Modal>

    <ConfirmDialog open={Boolean(deleteId)} title="Delete this conversation?" description="The transcript will be removed from this device. Orders and records with the pharmacy are unaffected."
      confirmLabel="Delete conversation" danger onClose={() => setDeleteId(null)} onConfirm={confirmDelete}/>
  </div>
}
