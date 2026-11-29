// Simulated, explicitly labelled prototype session. Never use for real authentication.
const SESSION_KEY = 'sahayak.session.v1'
const PREFS_KEY = 'sahayak.prefs.v1'
const DEFAULT_SESSION_MS = 1000 * 60 * 60 * 8

export const ROLE = { CUSTOMER: 'CUSTOMER', PHARMACIST: 'PHARMACIST' }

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

export function startSession(details) {
  const expiresAt = new Date(Date.now() + DEFAULT_SESSION_MS).toISOString()
  return write(SESSION_KEY, {
    userId: String(details.userId),
    role: details.role,
    pharmacyId: details.pharmacyId ? String(details.pharmacyId) : null,
    sessionId: details.sessionId || crypto.randomUUID(),
    expiresAt,
    name: details.name || '',
    language: details.language || 'en-IN',
    prototype: true,
  })
}

export function clearSession() {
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
  root.lang = prefs.language || 'en-IN'
}
