import React, {useCallback, useEffect, useMemo, useRef, useState} from 'react'
import {ArrowLeft, Bell, Check, ChevronDown, Clock3, History, Languages, MapPin, Maximize2, Menu, Mic, MicOff, MoreHorizontal, PanelRightClose, Pause, PhoneOff, Play, Plus, Search, Settings2, ShieldCheck, Trash2, UserRound, Volume2, VolumeX, X} from 'lucide-react'
import {apiGet, apiPost, errorMessage, formatTime, statusLabel, money, moneyExact} from '../api'
import {Button, ConfirmDialog, Field, IconButton, LanguageSelect, LoadingState, Modal, PreferencesMenu, Select, useAsync, useDebounced, usePopover, useToast} from '../components/ui'
import {VoiceOrb} from '../components/VoiceOrb'
import {LANGUAGES, t} from '../i18n'
import {Link, navigate} from '../router'
import {clearSession, getPrefs, getSession, setPrefs} from '../session'
import {useRealtime, publishLocal} from '../transport'
import {addMessage, conversationPreview, deleteConversation, ensureConversation, getConversation, groupConversations, listConversations, patchConversation} from './conversations'
import {PanelHost} from './panels'
import {useVoiceSession} from './useVoiceSession'

const VOICE_COPY = {
  idle: ['Ready when you are', 'Start one voice session. After that, speak naturally — there is no text box.'],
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

function Sidebar({conversations, activeId, collapsed, width, onToggle, onSelect, onNew, onRename, onDelete, onArchive}) {
  const [search, setSearch] = useState('')
  const [editing, setEditing] = useState(null)
  const [draft, setDraft] = useState('')
  const debounced = useDebounced(search, 200)
  const filtered = conversations.filter(item => `${item.title} ${item.id} ${conversationPreview(item)}`.toLowerCase().includes(debounced.toLowerCase()))
  const groups = groupConversations(filtered, {today: t('today'), yesterday: t('yesterday'), previousSeven: t('previousSeven'), older: t('older')})
  return <aside className={`customer-sidebar ${collapsed ? 'collapsed' : ''}`} style={collapsed ? undefined : {width}} aria-label="Conversation history">
    <div className="sidebar-top">
      {collapsed ? <IconButton icon={Plus} label="New conversation" onClick={onNew}/> : <Button variant="dark" icon={Plus} onClick={onNew}>{t('newConversation')}</Button>}
      <IconButton icon={Menu} label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} onClick={onToggle}/>
    </div>
    {!collapsed && <>
      <label className="sidebar-search"><Search size={16}/><input aria-label="Search conversations" value={search} onChange={event => setSearch(event.target.value)} placeholder="Search conversations"/></label>
      <div className="sidebar-scroll">
        {!groups.length && <p className="sidebar-empty">{search ? 'No conversations match.' : 'No conversations yet. Start one above.'}</p>}
        {groups.map(group => <div className="history-group" key={group.label}>
          <h3>{group.label}</h3>
          {group.items.map(item => <div className={`history-item ${item.id === activeId ? 'active' : ''}`} key={item.id}>
            {editing === item.id ? <form className="rename-form" onSubmit={event => {event.preventDefault();onRename(item.id, draft);setEditing(null)}}>
              <input autoFocus value={draft} onChange={event => setDraft(event.target.value)} aria-label="Conversation title"/>
              <button type="submit" aria-label="Save title"><Check size={14}/></button>
            </form> : <button className="history-open" onClick={() => onSelect(item.id)}>
              <span className="history-title">{item.title}</span>
              <small>{item.id.slice(0, 8)} · {formatTime(item.updatedAt)}</small>
              <span className="history-preview">{conversationPreview(item)}</span>
            </button>}
            <div className="history-actions">
              <button aria-label="Rename conversation" title="Rename" onClick={() => {setEditing(item.id);setDraft(item.title)}}><MoreHorizontal size={14}/></button>
              <button aria-label={item.archived ? 'Restore conversation' : 'Archive conversation'} title="Archive" onClick={() => onArchive(item.id)}><Clock3 size={14}/></button>
              <button aria-label="Delete conversation" title="Delete" onClick={() => onDelete(item.id)}><Trash2 size={14}/></button>
            </div>
          </div>)}
        </div>)}
      </div>
      <div className="sidebar-foot"><ShieldCheck size={14}/><span>Conversations stay on this device.</span></div>
    </>}
  </aside>
}

function Transcript({messages, interim, autoScroll, onAutoScrollChange, onJump}) {
  const endRef = useRef(null)
  useEffect(() => {
    if (autoScroll) endRef.current?.scrollIntoView({behavior: 'smooth', block: 'end'})
  }, [messages.length, interim, autoScroll])
  return <div className="transcript-wrap">
    <div className="transcript" onScroll={event => {
      const element = event.currentTarget
      const nearBottom = element.scrollHeight - element.scrollTop - element.clientHeight < 90
      if (nearBottom !== autoScroll) onAutoScrollChange(nearBottom)
    }} aria-live="polite" aria-label="Live transcript">
      {!messages.length && <div className="transcript-empty">Your conversation will appear here as you speak.</div>}
      {messages.map(message => <article key={message.id} className={`transcript-line role-${message.role} kind-${message.kind || 'normal'}`}>
        <div className="line-meta"><strong>{message.role === 'user' ? 'You' : message.role === 'assistant' ? 'Sahayak' : 'Notice'}</strong><time>{formatTime(message.at)}</time></div>
        <p>{message.text}</p>
        {message.intent && <small>Action: {statusLabel(message.intent)}</small>}
      </article>)}
      {interim && <article className="transcript-line role-user interim"><div className="line-meta"><strong>You</strong><time>now</time></div><p>{interim}</p></article>}
      <div ref={endRef}/>
    </div>
    {!autoScroll && messages.length > 0 && <button className="jump-latest" onClick={onJump}>Jump to latest</button>}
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
  return <div className="menu-panel profile-menu">
    <div className="profile-menu-head"><span>{(session.name || 'C')[0]}</span><div><strong>{session.name}</strong><small>Customer · demo session</small></div></div>
    {items.map(([label, Icon, action]) => <button key={label} onClick={action}><Icon size={16}/>{label}<ChevronDown size={13} className="chevron-right"/></button>)}
    <button className="menu-logout" onClick={async () => {await clearSession();navigate('/customer/login', {replace: true});onClose()}}>Log out <ArrowLeft size={15}/></button>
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
      <p className="fine-print">Sahayak understands mixed English, Hindi and Marathi speech.</p>
    </Modal>
    <Modal open={modal === 'accessibility'} title="Accessibility settings" onClose={() => setModal('')}><PreferencesMenu onClose={() => setModal('')}/></Modal>
    <Modal open={modal === 'privacy'} title="Privacy preferences" onClose={() => setModal('')}><PrivacyPanel onClose={() => setModal('')}/></Modal>
  </div>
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
  const toast = useToast()
  const profile = usePopover()
  const notificationsPopover = usePopover()
  const stageRef = useRef(null)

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
    if (conversationId && conversationId !== activeId) {
      ensureConversation(conversationId, 'New conversation', getPrefs().language)
      setActiveId(conversationId)
      setStarted(false)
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
    addMessage(activeId, message)
    if (message.role === 'user' || message.role === 'assistant') {
      const title = message.role === 'user' && message.text.length > 3 ? message.text.slice(0, 60) : undefined
      const current = getConversation(activeId)
      if (current && (!current.title || current.title === 'New conversation') && title) patchConversation(activeId, {title})
    }
  }, [activeId])

  const setPanelResult = useCallback((next, {remember = true} = {}) => {
    if (!next) { setPanel(null); return }
    setPanel(next)
    setPanelMinimized(false)
    setMobilePanel(true)
    if (remember) {
      setPanelHistory(history => [...history.slice(0, 99), next])
      setPanelIndex(history => history + 1)
    }
  }, [])

  const onUiAction = useCallback(action => {
    if (action.type === 'VOICE_RESULT') {
      const result = action.result
      if (result.ui_action === 'SHOW_COMPARISON' && result.pharmacy_comparison) {
        const code = result.pharmacy_comparison.quotes?.[0]?.items?.[0]?.medicine_code || result.matched_medicines?.[0]
        setPanelResult({type: 'MedicineSearchPanel', title: 'Medicine details & nearby prices', payload: {code}})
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

  const elderRecord = useAsync(session?.userId ? `/users/elders/${session.userId}` : null)
  const voice = useVoiceSession({conversationId: activeId, elderId: session?.userId, language: getPrefs().language, onMessage: addTranscript, onUiAction})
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
    if (event.type?.startsWith('ui.panel') || event.type?.startsWith('agent.')) {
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

  async function confirmPending() {
    if (!pending || !active) return
    setPendingBusy(true)
    try {
      const result = await apiPost(`/orders/${pending.orderId}/confirm`, {
        actor_type: 'ELDER', actor_id: String(session.userId), confirmed_via_ui: true,
        payment_method: 'CASH_ON_DELIVERY',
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

  function startVoice() {
    setStarted(true)
    voice.start()
  }
  function newConversation() {
    voice.end()
    const id = crypto.randomUUID()
    ensureConversation(id, 'New conversation', getPrefs().language)
    setActiveId(id)
    setStarted(false)
    setPanel(null)
    setPending(null)
    setMobileSidebar(false)
  }
  function selectConversation(id) {
    voice.end()
    setActiveId(id)
    setStarted(false)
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
  const panelSize = prefs.panelSize === 'large' ? 460 : 390

  return <div className="customer-app" style={{'--sidebar-w': `${sidebarWidth}px`, '--panel-w': `${panelSize}px`}}>
    <header className="app-topbar">
      <div className="topbar-left">
        <Link to="/" className="back-button" title="Back to home" aria-label="Back to home"><ArrowLeft size={19}/></Link>
        <IconButton icon={Menu} label="Toggle conversation history" className="mobile-only" onClick={() => setMobileSidebar(true)}/>
        <IconButton icon={Menu} label={collapsed ? 'Expand history' : 'Collapse history'} className="desktop-only" onClick={() => {const next = !collapsed;setPrefs({customerSidebarCollapsed: next});setLocalPrefs(getPrefs())}}/>
        <div className="conversation-heading"><span>{active?.title || 'New conversation'}</span><small>{active ? `${active.id.slice(0, 8)} · ${active.messages?.length || 0} messages` : 'Voice workspace'}</small></div>
      </div>
      <div className="topbar-right">
        <span className={`connection-pill ${realtimeStatus}`} title={`Realtime transport: ${realtimeStatus}`}><i/>{realtimeStatus === 'online' ? 'Live' : realtimeStatus === 'connecting' ? 'Connecting' : 'Offline'}</span>
        <LanguageSelect compact value={getPrefs().language} onChange={value => {setPrefs({language: value});setLocalPrefs(getPrefs())}}/>
        <div className="popover-wrap" ref={notificationsPopover.ref}>
          <IconButton icon={Bell} label="Notifications" onClick={() => notificationsPopover.setOpen(value => !value)}/>
          {notifications.length > 0 && <span className="notification-count">{notifications.length}</span>}
          {notificationsPopover.open && <div className="menu-panel notifications-menu">
            <h3>Notifications</h3>
            {!notifications.length && <p className="sidebar-empty">No updates yet.</p>}
            {notifications.map(item => <div key={item.id}><span>{item.text}</span><small>{formatTime(item.at)}</small></div>)}
          </div>}
        </div>
        <div className="popover-wrap" ref={profile.ref}>
          <button className="avatar-button" aria-label="Profile menu" onClick={() => profile.setOpen(value => !value)}>{(session?.name || 'C')[0]}</button>
          {profile.open && <ProfileMenu session={session} onClose={() => profile.setOpen(false)}/>}
        </div>
      </div>
    </header>

    <div className="customer-layout">
      <div className="desktop-sidebar">
        <Sidebar conversations={conversations} activeId={activeId} collapsed={collapsed} width={sidebarWidth}
          onToggle={() => {const next = !collapsed;setPrefs({customerSidebarCollapsed: next});setLocalPrefs(getPrefs())}}
          onSelect={selectConversation} onNew={newConversation} onRename={(id, title) => patchConversation(id, {title})}
          onDelete={setDeleteId} onArchive={id => {const item = getConversation(id);patchConversation(id, {archived: !item?.archived})}}/>
        {!collapsed && <div className="sidebar-resizer" role="separator" aria-label="Resize conversation sidebar" onPointerDown={event => {
          const startX = event.clientX
          const startWidth = sidebarWidth
          const move = moveEvent => setSidebarWidth(Math.min(380, Math.max(230, startWidth + moveEvent.clientX - startX)))
          const up = () => {document.removeEventListener('pointermove', move);document.removeEventListener('pointerup', up);localStorage.setItem('sahayak:sidebar-width', String(Math.min(380, Math.max(230, sidebarWidth))))}
          document.addEventListener('pointermove', move)
          document.addEventListener('pointerup', up)
        }}/>}
      </div>
      {mobileSidebar && <div className="overlay" onClick={() => setMobileSidebar(false)}>
        <div className="drawer drawer-left" onClick={event => event.stopPropagation()}>
          <IconButton icon={X} label="Close history" className="drawer-close" onClick={() => setMobileSidebar(false)}/>
          <Sidebar conversations={conversations} activeId={activeId} collapsed={false} width={300}
            onToggle={() => setMobileSidebar(false)} onSelect={selectConversation} onNew={newConversation}
            onRename={(id, title) => patchConversation(id, {title})} onDelete={setDeleteId}
            onArchive={id => patchConversation(id, {archived: !getConversation(id)?.archived})}/>
        </div>
      </div>}

      <main className="voice-stage" ref={stageRef}>
        {!started && <div className="stage-start">
          <div className="start-icon"><Mic size={26}/></div>
          <span className="eyebrow">CONTINUOUS VOICE SESSION</span>
          <h1>{messages.length ? 'Continue your conversation' : 'Talk naturally with Sahayak'}</h1>
          <p>{messages.length ? 'Your earlier messages are below. Resume when you are ready.' : 'Ask for medicines, nearby prices, prescription help or an order update. One start, then keep talking.'}</p>
          <Button variant="primary" size="lg" onClick={startVoice}><Mic size={19}/> {messages.length ? 'Resume voice session' : 'Start voice session'}</Button>
          {voice.permission === 'denied' && <p className="error" role="alert">{voice.error}</p>}
          {voice.permission === 'unsupported' && <p className="error" role="alert">{voice.error}</p>}
          <small>Your microphone is used only while the session is active.</small>
        </div>}
        {started && <>
          <div className="orb-area">
            <VoiceOrb phase={voice.phase} reducedMotion={prefs.reducedMotion} showLabel/>
            <h1 aria-live="polite">{copy[0]}</h1>
            <p>{copy[1]}</p>
            {voice.error && <div className="voice-error" role="alert"><span>{voice.error}</span><Button size="sm" onClick={startVoice}>Retry</Button></div>}
            {locationStatus && <p className="inline-note" role="status">{locationStatus}</p>}
          </div>
          <Transcript messages={messages} interim={voice.interim} autoScroll={autoScroll} onAutoScrollChange={setAutoScroll} onJump={() => setAutoScroll(true)}/>
          <div className="voice-dock" role="toolbar" aria-label="Voice controls">
            <label className="dock-control" title="Speaker volume">
              {voice.volume === 0 ? <VolumeX size={18}/> : <Volume2 size={18}/>}
              <input type="range" min="0" max="1" step="0.1" value={voice.volume} onChange={event => voice.setVolume(Number(event.target.value))} aria-label="Speaker volume"/>
            </label>
            <button className={`dock-button ${voice.phase === 'muted' ? 'active' : ''}`} onClick={voice.toggleMute} aria-label={voice.phase === 'muted' ? 'Unmute microphone' : 'Mute microphone'} title={voice.phase === 'muted' ? 'Unmute' : 'Mute'}>
              {voice.phase === 'muted' ? <MicOff size={19}/> : <Mic size={19}/>}<span>{voice.phase === 'muted' ? 'Unmute' : 'Mute'}</span>
            </button>
            <button className={`dock-button ${voice.phase === 'paused' ? 'active' : ''}`} onClick={voice.togglePause} aria-label={voice.phase === 'paused' ? 'Resume conversation' : 'Pause conversation'} title={voice.phase === 'paused' ? 'Resume' : 'Pause'}>
              {voice.phase === 'paused' ? <Play size={19}/> : <Pause size={19}/>}<span>{voice.phase === 'paused' ? 'Resume' : 'Pause'}</span>
            </button>
            <button className="dock-button danger" onClick={() => {voice.end();setStarted(false);addTranscript({role: 'system', text: 'Voice session ended. Your conversation was kept.'})}} aria-label="End session" title="End session">
              <PhoneOff size={19}/><span>End</span>
            </button>
          </div>
        </>}
      </main>

      {panel && !panelMinimized && <aside className="context-panel">
        <PanelHost panel={panel} context={{elderId: session.userId, pharmacyId: elderRecord.data?.trusted_pharmacy_id, pending, onChooseQuote: chooseQuote, onCancelDraft: cancelDraft}}
          onClose={() => setPanel(null)} onMinimize={() => setPanelMinimized(true)} onPrefs={prefs}
          onConfirmPending={confirmPending} pendingBusy={pendingBusy}/>
      </aside>}
      {panel && panelMinimized && <button className="panel-minimized" onClick={() => setPanelMinimized(false)} title="Expand assistant result"><Maximize2 size={17}/><span>{panel.title}</span></button>}
      {!panel && <aside className="context-panel empty-context">
        <div><PanelRightClose size={22}/><strong>Context appears here</strong><p>Ask about a medicine, order or prescription and Sahayak will open the right view.</p></div>
        <small>"Show again" reopens the last result</small>
      </aside>}
      {panel && mobilePanel && <div className="overlay mobile-panel-overlay" onClick={() => setMobilePanel(false)}><div className="drawer drawer-bottom" onClick={event => event.stopPropagation()}><PanelHost panel={panel} context={{elderId: session.userId, pharmacyId: active?.trusted_pharmacy_id, pending, onChooseQuote: chooseQuote, onCancelDraft: cancelDraft}} onClose={() => {setPanel(null);setMobilePanel(false)}} onMinimize={() => setMobilePanel(false)} onConfirmPending={confirmPending} pendingBusy={pendingBusy}/></div></div>}
    </div>

    <ConfirmDialog open={Boolean(deleteId)} title="Delete this conversation?" description="The transcript will be removed from this device. Orders and records with the pharmacy are unaffected."
      confirmLabel="Delete conversation" danger onClose={() => setDeleteId(null)} onConfirm={confirmDelete}/>
  </div>
}
