import React, {createContext, useCallback, useContext, useEffect, useMemo, useRef, useState} from 'react'
import {AlertTriangle, AudioLines, Check, ChevronDown, ChevronLeft, ChevronRight, CircleAlert, Info, LoaderCircle, RefreshCw, X} from 'lucide-react'
import {apiGet, errorMessage} from '../api'
import {LANGUAGES, t} from '../i18n'
import {applyPrefs, getPrefs, setPrefs} from '../session'

export function Brand({compact = false, onClick}) {
  const inner = <>
    <span className="brand-mark" aria-hidden="true"><AudioLines size={compact ? 16 : 19} strokeWidth={2.1}/></span>
    {!compact && <span className="brand-word">Sahayak</span>}
  </>
  return onClick ? <button className="brand" onClick={onClick} aria-label="Sahayak home">{inner}</button>
    : <a className="brand" href="/" aria-label="Sahayak home">{inner}</a>
}

const GLASS_LEVELS = new Set(['subtle', 'standard', 'elevated'])
function glassLevel(level) { return GLASS_LEVELS.has(level) ? level : 'standard' }

export function Button({variant = 'secondary', size = 'md', icon: Icon, children, className = '', level, ...props}) {
  return <button className={`btn btn-${variant} btn-${size} ${level ? `glass-${glassLevel(level)}` : ''} ${className}`} {...props}>
    {Icon && <Icon size={size === 'lg' ? 19 : 16} aria-hidden="true"/>}
    {children}
  </button>
}

export function IconButton({icon: Icon, label, active = false, className = '', ...props}) {
  return <button className={`icon-btn ${active ? 'is-active' : ''} ${className}`} aria-label={label} title={label} {...props}>
    <Icon size={18} aria-hidden="true"/>
  </button>
}

export function Panel({title, subtitle, actions, children, className = '', level = 'standard', ...props}) {
  return <section className={`panel glass-panel glass-${glassLevel(level)} ${className}`} {...props}>
    {(title || actions) && <div className="panel-head">
      <div>{title && <h2>{title}</h2>}{subtitle && <p>{subtitle}</p>}</div>
      {actions && <div className="panel-actions">{actions}</div>}
    </div>}
    {children}
  </section>
}

export function StatusPill({value, tone}) {
  const text = String(value || '').toLowerCase().replaceAll('_', ' ')
  const resolved = tone || ({
    delivered: 'green', accepted: 'green', verified: 'green', available: 'green', received: 'green',
    approved: 'blue', placed: 'blue', preparing: 'blue', preparing_dispatch: 'blue',
    pending: 'amber', under_review: 'amber', awaiting_customer_confirmation: 'amber',
    changes_proposed: 'amber', expiring: 'amber', draft: 'neutral', cancelled: 'red',
    rejected: 'red', error: 'red', blocked: 'red', expired: 'red', disconnected: 'red',
  }[text] || 'neutral')
  return <span className={`status-pill tone-${resolved}`}>{text.replace(/\b\w/g, c => c.toUpperCase())}</span>
}

export function DemoTag({label = 'Seeded demo data'}) {
  return <span className="demo-tag" title="Synthetic records used for this prototype">{label}</span>
}

export function EmptyState({icon: Icon = Info, title, description, action}) {
  return <div className="state-block">
    <span className="state-icon"><Icon size={22}/></span>
    <strong>{title || 'Nothing to show yet'}</strong>
    {description && <p>{description}</p>}
    {action}
  </div>
}

export function ErrorState({message, onRetry}) {
  return <div className="state-block error-block" role="alert">
    <span className="state-icon"><CircleAlert size={22}/></span>
    <strong>We couldn’t load this</strong>
    <p>{message}</p>
    {onRetry && <Button icon={RefreshCw} onClick={onRetry}>Try again</Button>}
  </div>
}

export function LoadingState({label = 'Loading…'}) {
  return <div className="state-block" role="status"><LoaderCircle className="spin" size={22}/><p>{label}</p></div>
}

export function Field({label, hint, error, children, className = '', ...props}) {
  return <label className={`field glass-field ${className}`} {...props}>
    <span className="field-label">{label}</span>
    {children}
    {hint && <small className="field-hint">{hint}</small>}
    {error && <small className="field-error" role="alert">{error}</small>}
  </label>
}

export function Select({value, onChange, options, label, className = '', ...props}) {
  return <select className={`select glass-input ${className}`} value={value} onChange={onChange} aria-label={label} {...props}>
    {options.map(option => {
      const item = typeof option === 'string' ? {value: option, label: option} : option
      return <option key={item.value} value={item.value}>{item.label}</option>
    })}
  </select>
}

export function LanguageSelect({value, onChange, compact = false}) {
  return <div className={`language-select ${compact ? 'compact' : ''}`}>
    {!compact && <span className="sr-only">{t('language', value)}</span>}
    <select aria-label="Language" value={value} onChange={event => onChange(event.target.value)}>
      {LANGUAGES.map(lang => <option key={lang.code} value={lang.code}>{compact ? lang.short : lang.label}</option>)}
    </select>
    <ChevronDown size={13} aria-hidden="true"/>
  </div>
}

export function Modal({open, title, description, onClose, children, footer, size = 'md', level = 'elevated'}) {
  const ref = useRef(null)
  useEffect(() => {
    if (!open) return
    const element = ref.current
    if (element?.showModal && !element.open) element.showModal()
    return () => { if (element?.open) element.close() }
  }, [open])
  if (!open) return null
  return <dialog ref={ref} className={`modal modal-${size} glass-${glassLevel(level)}`} onCancel={event => {event.preventDefault(); onClose?.()}}>
    <div className="modal-head">
      <div><h2>{title}</h2>{description && <p>{description}</p>}</div>
      <IconButton icon={X} label="Close dialog" onClick={onClose}/>
    </div>
    <div className="modal-body">{children}</div>
    {footer && <div className="modal-foot">{footer}</div>}
  </dialog>
}

export function ConfirmDialog({open, title = 'Please confirm', description, details, confirmLabel = 'Confirm', danger = false, busy = false, onConfirm, onClose}) {
  return <Modal open={open} title={title} description={description} onClose={onClose}
    footer={<>
      <Button onClick={onClose} disabled={busy}>Cancel</Button>
      <Button variant={danger ? 'danger' : 'primary'} disabled={busy} onClick={onConfirm}>
        {busy ? <><LoaderCircle className="spin" size={15}/> Working…</> : <><Check size={16}/>{confirmLabel}</>}
      </Button>
    </>}>
    {details && <div className="confirm-details">{details}</div>}
  </Modal>
}

export function Paginator({page, pageSize, total, onChange}) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  if (total <= pageSize) return null
  return <div className="paginator">
    <span>{(page - 1) * pageSize + 1}–{Math.min(page * pageSize, total)} of {total}</span>
    <IconButton icon={ChevronLeft} label="Previous page" disabled={page <= 1} onClick={() => onChange(page - 1)}/>
    <span className="page-number">{page} / {pages}</span>
    <IconButton icon={ChevronRight} label="Next page" disabled={page >= pages} onClick={() => onChange(page + 1)}/>
  </div>
}

export function DataTable({columns, rows, empty, loading, rowKey = row => row.id, onRowClick, compact = false}) {
  if (loading) return <LoadingState/>
  if (!rows?.length) return <EmptyState title={empty?.title || 'No matching records'} description={empty?.description}/>
  return <div className="table-wrap">
    <table className={compact ? 'compact' : ''}>
      <thead><tr>{columns.map(column => <th key={column.key}>{column.label}</th>)}</tr></thead>
      <tbody>{rows.map(row => <tr key={rowKey(row)} className={onRowClick ? 'clickable' : ''} onClick={() => onRowClick?.(row)}>
        {columns.map(column => <td key={column.key}>{column.render ? column.render(row) : row[column.key] ?? '—'}</td>)}
      </tr>)}</tbody>
    </table>
  </div>
}

export function Sparkline({data = [], label = 'Trend'}) {
  const values = data.map(item => Number(item.amount_inr ?? item.value ?? 0))
  const max = Math.max(...values, 1)
  const width = 240
  const height = 64
  const points = values.map((value, index) => {
    const x = (index / Math.max(values.length - 1, 1)) * width
    const y = height - (value / max) * (height - 8) - 4
    return `${x.toFixed(1)},${y.toFixed(1)}`
  }).join(' ')
  return <div className="sparkline" role="img" aria-label={`${label}: ${values.map(v => v.toFixed(0)).join(', ')}`}>
    <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">
      <polyline points={points} fill="none" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke"/>
      <polyline points={`0,${height} ${points} ${width},${height}`} fill="currentColor" opacity=".07" stroke="none"/>
    </svg>
    <div className="sparkline-labels"><span>{data[0]?.date || ''}</span><span>{data.at(-1)?.date || ''}</span></div>
  </div>
}

export function useDebounced(value, delay = 250) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(timer)
  }, [value, delay])
  return debounced
}

export function useAsync(endpoint, {enabled = true, initial = null, dependencies = []} = {}) {
  const [data, setData] = useState(initial)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(Boolean(enabled && endpoint))
  const controller = useRef(null)
  const load = useCallback(async () => {
    if (!enabled || !endpoint) { setLoading(false); return }
    controller.current?.abort()
    const next = new AbortController()
    controller.current = next
    setLoading(true)
    setError('')
    try {
      const result = await apiGet(endpoint, {signal: next.signal})
      if (!next.signal.aborted) setData(result)
    } catch (err) {
      if (err?.name !== 'AbortError' && !next.signal.aborted) setError(errorMessage(err))
    } finally {
      if (!next.signal.aborted) setLoading(false)
    }
  }, [endpoint, enabled])
  useEffect(() => { load(); return () => controller.current?.abort() }, [load, ...dependencies])
  return {data, error, loading, reload: load, setData}
}

const ToastContext = createContext(() => {})
export function ToastProvider({children}) {
  const [toasts, setToasts] = useState([])
  const push = useCallback((message, tone = 'info') => {
    const id = crypto.randomUUID()
    setToasts(list => [...list.slice(-3), {id, message, tone}])
    setTimeout(() => setToasts(list => list.filter(item => item.id !== id)), 4200)
  }, [])
  return <ToastContext.Provider value={push}>
    {children}
    <div className="toast-stack" aria-live="polite">{toasts.map(toast => <div key={toast.id} className={`toast tone-${toast.tone}`}>
      {toast.tone === 'error' ? <AlertTriangle size={16}/> : <Check size={16}/>}
      <span>{toast.message}</span>
      <button aria-label="Dismiss notification" onClick={() => setToasts(list => list.filter(item => item.id !== toast.id))}><X size={14}/></button>
    </div>)}</div>
  </ToastContext.Provider>
}
export const useToast = () => useContext(ToastContext)

export function PreferencesMenu({onClose}) {
  const prefs = getPrefs()
  const [local, setLocal] = useState(prefs)
  const update = patch => {
    const next = {...local, ...patch}
    setLocal(next)
    setPrefs(patch)
    applyPrefs()
  }
  return <div className="menu-panel">
    <h3>Accessibility & language</h3>
    <Field label="Interface language"><Select value={local.language} onChange={event => update({language: event.target.value})} options={LANGUAGES.map(l => ({value: l.code, label: l.label}))}/></Field>
    <Field label={`Text size · ${Math.round(local.textScale * 100)}%`} hint="Applies across both workspaces">
      <input type="range" min="0.9" max="1.35" step="0.05" value={local.textScale} onChange={event => update({textScale: Number(event.target.value)})}/>
    </Field>
    <label className="check-row"><input type="checkbox" checked={local.reducedMotion} onChange={event => update({reducedMotion: event.target.checked})}/> Reduce motion</label>
    <label className="check-row"><input type="checkbox" checked={local.highContrast} onChange={event => update({highContrast: event.target.checked})}/> High contrast</label>
    <Button onClick={onClose}>Done</Button>
  </div>
}

export function usePopover() {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  useEffect(() => {
    if (!open) return
    const close = event => { if (!ref.current?.contains(event.target)) setOpen(false) }
    document.addEventListener('pointerdown', close)
    return () => document.removeEventListener('pointerdown', close)
  }, [open])
  return {open, setOpen, ref}
}

/* --------------------------------------------------------------------------
   Glass system: named primitives over the same accessible base components.
   Levels: subtle (quiet surfaces), standard (cards), elevated (popovers).
   -------------------------------------------------------------------------- */
export function GlassPanel(props) { return <Panel {...props}/> }
export function GlassCard({level = 'subtle', className = '', children, ...props}) {
  return <div className={`glass-card glass-${glassLevel(level)} ${className}`} {...props}>{children}</div>
}
export function GlassButton({level = 'standard', ...props}) { return <Button level={level} {...props}/> }
export function GlassInput({className = '', ...props}) { return <input className={`glass-input ${className}`} {...props}/> }
export function GlassSelect(props) { return <Select {...props}/> }
export function GlassModal(props) { return <Modal {...props}/> }
export function GlassPopover({open = true, level = 'elevated', className = '', children, ...props}) {
  if (!open) return null
  return <div className={`menu-panel glass-popover glass-${glassLevel(level)} ${className}`} {...props}>{children}</div>
}
export function GlassDropdown(props) { return <GlassPopover {...props}/> }
export function GlassTooltip({label, className = '', children, ...props}) {
  return <span className={`glass-tooltip ${className}`} data-tooltip={label} {...props}>{children}</span>
}
export function GlassDrawer({side = 'left', level = 'elevated', className = '', children, ...props}) {
  return <div className={`drawer drawer-${side} glass-drawer glass-${glassLevel(level)} ${className}`} {...props}>{children}</div>
}
export function GlassHeader({className = '', children, ...props}) {
  return <header className={`app-topbar glass-header glass-elevated ${className}`} {...props}>{children}</header>
}
export function GlassSidebar({className = '', children, ...props}) {
  return <aside className={`customer-sidebar glass-sidebar glass-standard ${className}`} {...props}>{children}</aside>
}
export function GlassComposer({className = '', children, ...props}) {
  return <form className={`composer-box glass-composer glass-elevated ${className}`} {...props}>{children}</form>
}

export function useMemoValue(factory, deps) {
  return useMemo(factory, deps)
}
