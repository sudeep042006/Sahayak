import React, {useEffect, useState} from 'react'
import {createRoot} from 'react-dom/client'
import './app.css'
import {ToastProvider} from './components/ui'
import {JudgeGuideModal} from './components/JudgeGuideModal'
import {Access} from './auth'
import {CustomerApp} from './customer/CustomerApp'
import {PharmacyApp} from './pharmacy/PharmacyApp'
import {Site} from './site'
import {installPointerSpotlight} from './effects'
import {applyPrefs, getPrefs, getSession, restoreSession, forgetSession, ROLE} from './session'
import {match, navigate, usePath} from './router'

const PHARMACY_PAGES = new Set(['dashboard', 'orders', 'prescriptions', 'inventory', 'procurement', 'pre-orders', 'suppliers', 'policies', 'analytics', 'settings'])
const PHARMACY_HOME = '/pharmacy/dashboard'
const CUSTOMER_HOME = '/customer/app'

function LegacyRoute({path}) {
  const captain = match('/captain/:token', path)
  const [ready, setReady] = useState(false)
  const [component, setComponent] = useState(null)
  useEffect(() => {
    let live = true
    ;(async () => {
      await import('./style.css')
      await import('./workspace.css')
      if (!live) return
      if (captain) {
        const {Captain} = await import('./captain')
        if (live) setComponent(() => <Captain Brand={() => <a className="brand" href="/"><span className="brand-mark">S</span>Sahayak</a>} token={captain.token}/>)
      } else {
        const {Care} = await import('./workspaces')
        if (live) setComponent(() => <Care Brand={() => <a className="brand" href="/"><span className="brand-mark">S</span>Sahayak</a>}/>)
      }
      if (live) setReady(true)
    })()
    return () => { live = false }
  }, [path])
  if (!ready || !component) return <div className="route-loading">Loading…</div>
  return component
}

function Guard({role, children}) {
  const session = getSession()
  useEffect(() => {
    if (!session) navigate(role === ROLE.CUSTOMER ? '/customer/login' : '/pharmacy/login', {replace: true})
    else if (session.role !== role) navigate(session.role === ROLE.CUSTOMER ? CUSTOMER_HOME : PHARMACY_HOME, {replace: true})
  }, [session?.role, session?.userId, role])
  if (!session || session.role !== role) return <div className="route-loading">Checking your session…</div>
  return children
}

function App() {
  const [path] = usePath()
  const [checked,setChecked]=useState(false)
  useEffect(()=>{fetch('/api/session',{cache:'no-store'}).then(r=>r.json()).then(server=>{if(server)restoreSession(server);else if(getSession())forgetSession()}).finally(()=>setChecked(true))},[])
  const [, force] = useState(0)
  useEffect(() => {
    applyPrefs(getPrefs())
    const stopSpotlight = installPointerSpotlight()
    const update = () => { applyPrefs(getPrefs()); force(value => value + 1) }
    window.addEventListener('sahayak:session', update)
    window.addEventListener('sahayak:prefs', update)
    return () => {
      stopSpotlight()
      window.removeEventListener('sahayak:session', update)
      window.removeEventListener('sahayak:prefs', update)
    }
  }, [])
  useEffect(() => {
    const titles = {
      '/': 'Sahayak · Voice-first healthcare & pharmacy',
      '/customer/login': 'Customer sign in · Sahayak',
      '/customer/register': 'Customer registration · Sahayak',
      '/pharmacy/login': 'Pharmacy sign in · Sahayak',
      '/pharmacy/register': 'Pharmacy registration · Sahayak',
    }
    document.title = titles[path] || 'Sahayak workspace'
  }, [path])

  const signed=getSession()
  useEffect(()=>{if(checked && signed && (path==='/'||/\/(login|register)$/.test(path)))navigate(signed.role===ROLE.CUSTOMER?CUSTOMER_HOME:PHARMACY_HOME,{replace:true})},[path,checked,signed?.role])
  if(!checked)return <div className="route-loading">Opening workspace…</div>
  if (path === '/') return <Site/>
  if (path === '/customer/login') return <Access role={ROLE.CUSTOMER} mode="login"/>
  if (path === '/customer/register') return <Access role={ROLE.CUSTOMER} mode="register"/>
  if (path === '/pharmacy/login') return <Access role={ROLE.PHARMACIST} mode="login"/>
  if (path === '/pharmacy/register') return <Access role={ROLE.PHARMACIST} mode="register"/>
  if (path === '/customer/app') return <Guard role={ROLE.CUSTOMER}><CustomerApp/></Guard>
  const conversation = match('/customer/conversations/:id', path)
  if (conversation) return <Guard role={ROLE.CUSTOMER}><CustomerApp conversationId={conversation.id}/></Guard>
  const pharmacyPage = match('/pharmacy/:page', path)
  if (pharmacyPage) {
    const page = PHARMACY_PAGES.has(pharmacyPage.page) ? pharmacyPage.page : 'dashboard'
    const selected = new URLSearchParams(location.search).get('order')
    return <Guard role={ROLE.PHARMACIST}><PharmacyApp page={page}
      navigatePage={id => navigate(`/pharmacy/${id}`, {replace: false})}
      selectedId={selected} onSelectOrder={id => {
        const url = new URL(location.href)
        url.searchParams.set('order', id)
        history.replaceState({}, '', url)
      }}/></Guard>
  }
  if (path === '/care') return <Guard role={ROLE.CUSTOMER}><LegacyRoute path={path}/></Guard>
  const captain = match('/captain/:token', path)
  if (captain) return <LegacyRoute path={path}/>
  return <div className="not-found"><h1>Page not found</h1><p>The page you requested does not exist.</p><button className="btn btn-primary" onClick={() => navigate('/')}>Return home</button></div>
}

createRoot(document.getElementById('root')).render(<ToastProvider><JudgeGuideModal/><App/></ToastProvider>)
