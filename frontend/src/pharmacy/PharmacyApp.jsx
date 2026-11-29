import React, {useCallback, useEffect, useMemo, useState} from 'react'
import {Activity, ArrowLeft, BarChart3, Bell, Boxes, ChevronDown, ClipboardCheck, FileText, History, LayoutGrid, Menu, Package, PanelRightClose, Search, Settings2, ShieldCheck, ShoppingCart, Store, Truck, UsersRound, X} from 'lucide-react'
import {apiGet, errorMessage, formatTime, statusLabel} from '../api'
import {Brand, Button, IconButton, Modal, useAsync, useDebounced, usePopover, useToast} from '../components/ui'
import {clearSession, getPrefs, getSession, setPrefs} from '../session'
import {navigate} from '../router'
import {useRealtime} from '../transport'
import {PharmacyAgent} from './PharmacyAgent'
import {Analytics, Dashboard, Inventory, Orders, Policies, Prescriptions, PurchasePage, Settings, Suppliers} from './pages'

const NAV = [
  {group: 'Workspace', items: [
    {id: 'dashboard', path: '/pharmacy/dashboard', label: 'Overview', icon: LayoutGrid},
    {id: 'orders', path: '/pharmacy/orders', label: 'Orders', icon: ClipboardCheck},
    {id: 'prescriptions', path: '/pharmacy/prescriptions', label: 'Prescriptions', icon: FileText},
  ]},
  {group: 'Inventory', items: [
    {id: 'inventory', path: '/pharmacy/inventory', label: 'Inventory & batches', icon: Boxes},
    {id: 'procurement', path: '/pharmacy/procurement', label: 'Procurement', icon: ShoppingCart},
    {id: 'pre-orders', path: '/pharmacy/pre-orders', label: 'Pre-orders', icon: Package},
    {id: 'suppliers', path: '/pharmacy/suppliers', label: 'Suppliers', icon: Truck},
  ]},
  {group: 'Business', items: [
    {id: 'policies', path: '/pharmacy/policies', label: 'Policies', icon: ShieldCheck},
    {id: 'analytics', path: '/pharmacy/analytics', label: 'Analytics', icon: BarChart3},
  ]},
  {group: 'Intelligence', items: [
    {id: 'agent', path: null, label: 'AI assistant', icon: Activity},
    {id: 'settings', path: '/pharmacy/settings', label: 'Settings', icon: Settings2},
  ]},
]

const SEARCH_ITEMS = NAV.flatMap(group => group.items.filter(item => item.path).map(item => ({...item, group: group.group})))

function Sidebar({page, collapsed, onToggle, onNavigate, pharmacy, onOpenAgent, onLogout}) {
  const items = <nav aria-label="Pharmacy navigation">
    {NAV.map(group => <div className="rail-group" key={group.group}>
      {!collapsed && <span className="rail-label">{group.group}</span>}
      {group.items.map(item => {
        const Icon = item.icon
        const active = item.id === page || (item.id === 'agent' && false)
        return <button key={item.id} className={`rail-link ${active ? 'current' : ''}`} title={collapsed ? item.label : undefined}
          onClick={() => item.id === 'agent' ? onOpenAgent() : onNavigate(item.id)}>
          <Icon size={18} aria-hidden="true"/>{!collapsed && <span>{item.label}</span>}
        </button>
      })}
    </div>)}
  </nav>
  return <aside className={`pharmacy-sidebar ${collapsed ? 'collapsed' : ''}`}>
    <div className="sidebar-brand"><Brand compact={collapsed}/><button aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} onClick={onToggle}><Menu size={18}/></button></div>
    {!collapsed && <div className="pharmacy-identity"><span className="identity-mark"><Store size={18}/></span><div><strong>{pharmacy?.name || 'Your pharmacy'}</strong><small>Licence {pharmacy?.license_number || '—'}</small></div></div>}
    <div className="sidebar-scroll">{items}</div>
    <div className="sidebar-account">
      {!collapsed && <div className="account-copy"><strong>{pharmacy?.pharmacist_name || 'Pharmacist'}</strong><small>Signed in · demo session</small></div>}
      <Button size="sm" variant="ghost" onClick={async () => {await clearSession();navigate('/pharmacy/login', {replace: true})}}>{!collapsed && 'Log out'}</Button>
      <button className="account-logout-icon" aria-label="Log out" title="Log out" onClick={async () => {await clearSession();navigate('/pharmacy/login', {replace: true})}}><ArrowLeft size={17}/></button>
    </div>
  </aside>
}

function CommandPalette({open, onClose, onNavigate, onOpenAgent}) {
  const [query, setQuery] = useState('')
  const debounced = useDebounced(query, 120)
  const results = SEARCH_ITEMS.filter(item => `${item.label} ${item.group}`.toLowerCase().includes(debounced.toLowerCase()))
  useEffect(() => { if (open) setQuery('') }, [open])
  if (!open) return null
  return <div className="overlay command-overlay" onClick={onClose}>
    <div className="command-palette" onClick={event => event.stopPropagation()}>
      <label className="command-search"><Search size={19}/><input autoFocus value={query} onChange={event => setQuery(event.target.value)} placeholder="Search pages and actions…" aria-label="Search workspace"/></label>
      <div className="command-results">
        {!results.length && <p className="sidebar-empty">No page matches “{query}”.</p>}
        {results.map(item => <button key={item.id} onClick={() => {onNavigate(item.id);onClose()}}>
          <item.icon size={17}/><span><strong>{item.label}</strong><small>{item.group}</small></span><ChevronDown size={14} className="chevron-right"/>
        </button>)}
        <button onClick={() => {onOpenAgent();onClose()}}><Activity size={17}/><span><strong>Ask the assistant</strong><small>Intelligence</small></span><ChevronDown size={14} className="chevron-right"/></button>
      </div>
      <small>Press Esc to close · Ctrl+K to open</small>
    </div>
  </div>
}

export function PharmacyApp({page, navigatePage, selectedId, onSelectOrder}) {
  const session = getSession()
  const pid = session?.pharmacyId
  const toast = useToast()
  const [revision, setRevision] = useState(0)
  const [prefs, setLocalPrefs] = useState(getPrefs())
  const [agentOpen, setAgentOpen] = useState(false)
  const [searchOpen, setSearchOpen] = useState(false)
  const [mobileSidebar, setMobileSidebar] = useState(false)
  const [notifications, setNotifications] = useState([])
  const profile = usePopover()
  const notificationsPopover = usePopover()
  const pharmacies = useAsync('/users/pharmacies')
  const pharmacy = (pharmacies.data || []).find(item => String(item.id) === String(pid))
  const collapsed = prefs.pharmacySidebarCollapsed

  const refresh = useCallback(() => setRevision(value => value + 1), [])
  const updatePrefs = patch => { setPrefs(patch); setLocalPrefs(getPrefs()) }

  useEffect(() => {
    document.title = `${NAV.flatMap(group => group.items).find(item => item.id === page)?.label || 'Workspace'} · Sahayak`
    setLocalPrefs(getPrefs())
  }, [page])
  useEffect(() => {
    const onKey = event => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); setSearchOpen(value => !value) }
      if (event.key === 'Escape') setSearchOpen(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
  useEffect(() => {
    const handler = event => {
      const detail = event.detail
      if (!detail?.message) return
      toast(detail.message, detail.tone || 'info')
      setNotifications(list => [{id: `${Date.now()}-${detail.message}`, text: detail.message, at: new Date().toISOString()}, ...list].slice(0, 8))
    }
    window.addEventListener('sahayak:toast', handler)
    return () => window.removeEventListener('sahayak:toast', handler)
  }, [toast])

  const handleEvent = useCallback(event => {
    if (!event.type) return
    setNotifications(list => [{id: event.at || `${Date.now()}`, text: event.payload?.message || statusLabel(event.type), at: event.at || new Date().toISOString()}, ...list].slice(0, 8))
    if (['inventory.adjusted', 'procurement.status', 'prescription.reviewed', 'order.placed', 'agent.mutation_confirmed'].includes(event.type)) refresh()
  }, [refresh])
  const realtime = useRealtime({role: 'PHARMACIST', pharmacyId: pid, onEvent: handleEvent})

  function go(id) { navigatePage(id); setMobileSidebar(false); setPageQuery('') }
  const [pageQuery, setPageQuery] = useState('')

  const common = {pid, pharmacy, revision, refresh, onNavigate: go}
  let content
  switch (page) {
    case 'orders': content = <Orders {...common} selectedId={selectedId} onSelectOrder={onSelectOrder}/>; break
    case 'prescriptions': content = <Prescriptions {...common} selectedId={selectedId} onSelect={onSelectOrder}/>; break
    case 'inventory': content = <Inventory {...common}/>; break
    case 'procurement': content = <PurchasePage {...common} kind="PURCHASE"/>; break
    case 'pre-orders': content = <PurchasePage {...common} kind="PREORDER"/>; break
    case 'suppliers': content = <Suppliers {...common}/>; break
    case 'policies': content = <Policies {...common}/>; break
    case 'analytics': content = <Analytics {...common}/>; break
    case 'settings': content = <Settings {...common}/>; break
    default: content = <Dashboard {...common}/>
  }

  const breadcrumb = NAV.find(group => group.items.some(item => item.id === page))?.group || 'Workspace'
  const currentLabel = NAV.flatMap(group => group.items).find(item => item.id === page)?.label || 'Overview'

  return <div className={`pharmacy-app ${agentOpen ? 'with-agent' : ''}`}>
    <div className="desktop-sidebar"><Sidebar page={page} collapsed={collapsed} onToggle={() => updatePrefs({pharmacySidebarCollapsed: !collapsed})} onNavigate={go} pharmacy={pharmacy} onOpenAgent={() => setAgentOpen(true)} onLogout={async () => {await clearSession();navigate('/pharmacy/login', {replace: true})}}/></div>
    {mobileSidebar && <div className="overlay" onClick={() => setMobileSidebar(false)}><div className="drawer drawer-left" onClick={event => event.stopPropagation()}>
      <IconButton icon={X} label="Close navigation" className="drawer-close" onClick={() => setMobileSidebar(false)}/>
      <Sidebar page={page} collapsed={false} onToggle={() => setMobileSidebar(false)} onNavigate={go} pharmacy={pharmacy} onOpenAgent={() => {setAgentOpen(true);setMobileSidebar(false)}} onLogout={async () => {await clearSession();navigate('/pharmacy/login', {replace: true})}}/>
    </div></div>}
    <div className="pharmacy-main">
      <header className="pharmacy-topbar">
        <div className="topbar-left">
          <IconButton icon={Menu} label="Open navigation" className="mobile-only" onClick={() => setMobileSidebar(true)}/>
          <nav className="breadcrumbs" aria-label="Breadcrumb"><span>Workspace</span><span className="crumb-divider">/</span><span>{breadcrumb}</span><span className="crumb-divider">/</span><strong>{currentLabel}</strong></nav>
        </div>
        <div className="topbar-right">
          <button className="global-search" onClick={() => setSearchOpen(true)}><Search size={16}/><span>Search workspace</span><kbd>Ctrl K</kbd></button>
          <span className={`connection-pill ${realtime}`} title={`Realtime transport: ${realtime}`}><i/>{realtime === 'online' ? 'Live' : realtime === 'connecting' ? 'Connecting' : 'Offline'}</span>
          <div className="popover-wrap" ref={notificationsPopover.ref}>
            <IconButton icon={Bell} label="Notifications" onClick={() => notificationsPopover.setOpen(value => !value)}/>
            {notifications.length > 0 && <span className="notification-count">{notifications.length}</span>}
            {notificationsPopover.open && <div className="menu-panel notifications-menu"><h3>Notifications</h3>
              {!notifications.length && <p className="sidebar-empty">No updates yet.</p>}
              {notifications.map(item => <div key={item.id}><span>{item.text}</span><small>{formatTime(item.at)}</small></div>)}
            </div>}
          </div>
          <Button variant={agentOpen ? 'primary' : 'secondary'} size="sm" icon={Activity} onClick={() => setAgentOpen(value => !value)}>{agentOpen ? 'Hide assistant' : 'Ask assistant'}</Button>
          <div className="popover-wrap" ref={profile.ref}>
            <button className="avatar-button" aria-label="Pharmacy account menu" onClick={() => profile.setOpen(value => !value)}>{(pharmacy?.pharmacist_name || 'P')[0]}</button>
            {profile.open && <div className="menu-panel profile-menu">
              <div className="profile-menu-head"><span>{(pharmacy?.pharmacist_name || 'P')[0]}</span><div><strong>{pharmacy?.pharmacist_name || 'Pharmacist'}</strong><small>{pharmacy?.name || `Pharmacy ${pid}`}</small></div></div>
              <button onClick={() => {go('settings');profile.setOpen(false)}}><Settings2 size={16}/> Workspace settings<ChevronDown size={13} className="chevron-right"/></button>
              <button onClick={() => {go('orders');profile.setOpen(false)}}><History size={16}/> Recent activity<ChevronDown size={13} className="chevron-right"/></button>
              <button className="menu-logout" onClick={async () => {await clearSession();navigate('/pharmacy/login', {replace: true})}}>Sign out<ArrowLeft size={15}/></button>
            </div>}
          </div>
        </div>
      </header>
      <main className="pharmacy-content">{content}</main>
    </div>
    {agentOpen && <PharmacyAgent pid={pid} page={page} open={agentOpen} onClose={() => setAgentOpen(false)} onMutated={refresh} onNavigate={go}/>}
    <CommandPalette open={searchOpen} onClose={() => setSearchOpen(false)} onNavigate={go} onOpenAgent={() => setAgentOpen(true)}/>
  </div>
}
