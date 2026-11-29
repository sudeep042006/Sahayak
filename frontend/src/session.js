// Simulated, explicitly labelled prototype session. Never use for real authentication.
const SESSION_KEY = 'sahayak.session.v1'
const PREFS_KEY = 'sahayak.prefs.v1'
const DEFAULT_SESSION_MS = 1000 * 60 * 60 * 8

export const ROLE = { CUSTOMER: 'CUSTOMER', PHARMACIST: 'PHARMACIST' }

export function uuid() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  if (typeof crypto !== 'undefined' && typeof crypto.getRandomValues === 'function') {
    const bytes = crypto.getRandomValues(new Uint8Array(16))
    bytes[6] = (bytes[6] & 0x0f) | 0x40
    bytes[8] = (bytes[8] & 0x3f) | 0x80
    const hex = Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('')
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, c => {
    const r = (Math.random() * 16) | 0
    return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16)
  })
}

function read(key, fallback) {
  try {
    const raw = localStorage.getItem(key)
    return raw ? JSON.parse(raw) : fallback
  } catch {
    return fallback
  }
}

function write(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)) } catch { /* storage disabled */ }
  window.dispatchEvent(new CustomEvent('sahayak:session'))
  return value
}

export function getSession() {
  const value = read(SESSION_KEY, null)
  if (!value || !value.role || !value.userId) return null
  if (value.expiresAt && Date.now() > new Date(value.expiresAt).getTime()) {
    localStorage.removeItem(SESSION_KEY)
    return null
  }
  return value
}

export async function startSession(details) {
  const payload = JSON.stringify({role:details.role===ROLE.CUSTOMER?'USER':'PHARMACY',profile_id:Number(details.userId)})
  let response = await fetch('/api/session/login',{method:'POST',headers:{'Content-Type':'application/json'},body:payload})
  if (response.status === 409) {
    await fetch('/api/session/logout', {method: 'POST'})
    response = await fetch('/api/session/login',{method:'POST',headers:{'Content-Type':'application/json'},body:payload})
  }
  if(!response.ok)throw Error(response.status===409?'Sign out of the current workspace first.':'Could not start the demo session.')
  const server=await response.json()
  sessionStorage.setItem('profile-'+server.role,String(server.profile_id))
  const expiresAt = server.expires
  return write(SESSION_KEY, {
    userId: String(details.userId),
    role: details.role,
    pharmacyId: details.pharmacyId ? String(details.pharmacyId) : null,
    sessionId: details.sessionId || uuid(),
    expiresAt,
    name: details.name || '',
    language: details.language || 'en-IN',
    prototype: true,
  })
}

export async function clearSession() {
  const r=await fetch('/api/session/logout',{method:'POST'});if(!r.ok)throw Error('Could not sign out.')
  forgetSession()
}

export function restoreSession(server){
  const role=server.role==='USER'?ROLE.CUSTOMER:ROLE.PHARMACIST
  const previous=getSession()
  if(previous?.role===role && String(previous.userId)===String(server.profile_id))return
  sessionStorage.setItem('profile-'+server.role,String(server.profile_id))
  write(SESSION_KEY,{role,userId:String(server.profile_id),pharmacyId:server.role==='PHARMACY'?String(server.profile_id):null,expiresAt:server.expires,language:'en-IN',prototype:true})
}
export function forgetSession(){
  try { localStorage.removeItem(SESSION_KEY) } catch { /* storage disabled */ }
  window.dispatchEvent(new CustomEvent('sahayak:session'))
}

export function subscribeSession(listener) {
  window.addEventListener('sahayak:session', listener)
  window.addEventListener('storage', listener)
  return () => {
    window.removeEventListener('sahayak:session', listener)
    window.removeEventListener('storage', listener)
  }
}

const DEFAULT_PREFS = {
  language: 'en-IN',
  textScale: 1,
  reducedMotion: false,
  highContrast: false,
  customerSidebarCollapsed: false,
  pharmacySidebarCollapsed: false,
  panelSize: 'normal',
  theme: 'light',
}

export function getPrefs() {
  return { ...DEFAULT_PREFS, ...read(PREFS_KEY, {}) }
}

export function setPrefs(patch) {
  return write(PREFS_KEY, { ...getPrefs(), ...patch })
}

export function applyPrefs(prefs = getPrefs()) {
  const root = document.documentElement
  root.style.setProperty('--text-scale', String(prefs.textScale || 1))
  root.dataset.motion = prefs.reducedMotion ? 'reduced' : 'full'
  root.dataset.contrast = prefs.highContrast ? 'high' : 'normal'
  root.dataset.theme = prefs.theme === 'dark' ? 'dark' : 'light'
  root.lang = prefs.language || 'en-IN'
}
