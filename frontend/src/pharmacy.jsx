import {Prescriptions} from './prescriptions'
import {Advisor} from './advisor'
import {Logout,useRail} from './chrome'
import {Operations} from './workspaces'
import React, {useEffect, useRef, useState} from 'react'
import {ArrowRight, Box, ClipboardList, LayoutDashboard, PackageCheck, RefreshCw, Search, ShieldCheck, Sparkles, Store, Truck} from 'lucide-react'
import {api, money, statusLabel} from './api'

const views = [[LayoutDashboard,'Overview'],[ClipboardList,'Orders'],[ShieldCheck,'Prescriptions'],[Box,'Catalog'],[Sparkles,'Price comparison'],[Box,'Stock'],[ClipboardList,'Procurement'],[PackageCheck,'Payments'],[Store,'Locations'],[ShieldCheck,'Policies']]
const labels = {PLACED:'Start review',UNDER_REVIEW:'Accept order',APPROVED:'Accept order',ACCEPTED:'Dispatch order',OUT_FOR_DELIVERY:'Mark delivered'}
const actions = {PLACED:'review',UNDER_REVIEW:'accept',APPROVED:'accept',ACCEPTED:'dispatch',OUT_FOR_DELIVERY:'deliver'}

export function Pharmacy({Brand}) {
  const [small,toggle]=useRail('pharmacy')
  const [pharmacies,setPharmacies] = useState([])
  const [pharmacyId,setPharmacyId] = useState('')
  const [orders,setOrders] = useState([])
  const [elders,setElders] = useState([])
  const [catalog,setCatalog] = useState([])
  const [queueSearch,setQueueSearch] = useState('')
  const [focusId,setFocusId] = useState(null)
  const [view,setView] = useState('Overview')
  const [query,setQuery] = useState('')
  const [filter,setFilter] = useState('')
  const [quotes,setQuotes] = useState(null)
  const [selected,setSelected] = useState(null)
  const [captainLink,setCaptainLink] = useState('')
  const [verified,setVerified] = useState(false)
  const [busy,setBusy] = useState(false)
  const [catalogBusy,setCatalogBusy] = useState(false)
  const [error,setError] = useState('')
  const [catalogError,setCatalogError] = useState('')
  const dialog = useRef(null)
  const quoteRequest = useRef(0)
  const pharmacy = pharmacies.find(item => String(item.id) === pharmacyId)

  useEffect(() => {
    let active = true
    Promise.all([api('/users/pharmacies'),api('/session/roster')]).then(([stores,customers]) => {
      if (!active) return
      setPharmacies(stores)
      setPharmacyId(String(stores.find(p=>String(p.id)===sessionStorage.getItem('profile-PHARMACY'))?.id ?? stores[0]?.id ?? ''))
      setElders(customers)
    }).catch(err => {if (active) setError(err.message)})
    return () => {active = false;quoteRequest.current++}
  },[])
  useEffect(() => {
    let active = true
    if (pharmacyId) {
      setBusy(true)
      setError('')
      api('/orders?pharmacy_id=' + pharmacyId).then(data => {if (active) setOrders(data)})
        .catch(err => {if (active) setError(err.message)})
        .finally(() => {if (active) setBusy(false)})
    }
    return () => {active = false}
  },[pharmacyId])
  useEffect(() => {
    let active = true
    if (view === 'Catalog' || view === 'Price comparison') {
      setCatalogBusy(true)
      setCatalogError('')
      setCatalog([])
      const timer = setTimeout(() => {
        api('/catalog/medicines?' + new URLSearchParams({q:query,include_blocked:'false'}))
          .then(data => {if (active) setCatalog(data)})
          .catch(err => {if (active) setCatalogError(err.message)})
          .finally(() => {if (active) setCatalogBusy(false)})
      },200)
      return () => {active = false;clearTimeout(timer)}
    }
  },[query,view])

  const placed = orders.filter(o => o.status !== 'DRAFT')
  const visible = placed.filter(o => [o.order_number,elders.find(e=>e.id===o.elder_id)?.name,...o.items.map(i=>i.medicine_name)].join(' ').toLowerCase().includes(queueSearch.toLowerCase()) && (view !== 'Prescriptions' || o.requires_prescription) && (!filter || o.status === filter))
  const focus = visible.find(o=>o.id===focusId) || visible[0]
  const stats = [[ClipboardList,'New orders',placed.filter(o => o.status === 'PLACED').length],[ShieldCheck,'Prescription review',placed.filter(o => o.requires_prescription && !o.prescription_verified && ['PLACED','UNDER_REVIEW','APPROVED'].includes(o.status)).length],[PackageCheck,'Ready to dispatch',placed.filter(o => o.status === 'ACCEPTED').length],[Truck,'Out for delivery',placed.filter(o => o.status === 'OUT_FOR_DELIVERY').length]]

  function navigate(name) {
    quoteRequest.current++
    setView(name)
    setFilter('')
    setQuery('')
    setQuotes(null)
  }
  function openOrder(order) {
    setCaptainLink('')
    setSelected(order)
    setVerified(order.prescription_verified)
    dialog.current.showModal()
  }
  async function compare(medicine) {
    const current = ++quoteRequest.current
    setQuotes(null)
    setCatalogError('')
    try {
      const result = await api('/catalog/compare?codes=' + encodeURIComponent(medicine.code))
      if (current === quoteRequest.current) setQuotes(result.quotes)
    } catch (err) {if (current === quoteRequest.current) setCatalogError(err.message)}
  }
  async function refresh() {
    setBusy(true)
    setError('')
    try {setOrders(await api('/orders?pharmacy_id=' + pharmacyId))}
    catch (err) {setError(err.message)}
    finally {setBusy(false)}
  }
  async function createCaptainLink() {
    setBusy(true)
    setError('')
    try {
      const result = await api('/tracking/orders/' + selected.id + '/captain-link',{pharmacy_id:Number(pharmacyId)})
      setCaptainLink(location.origin + location.pathname + '#/captain/' + result.token)
    } catch (err) {setError(err.message)}
    finally {setBusy(false)}
  }
  async function advance() {
    setBusy(true)
    setError('')
    try {
      const updated = await api('/orders/' + selected.id + '/' + actions[selected.status],{
        pharmacist_name:pharmacy.pharmacist_name,
        ...(['PLACED','UNDER_REVIEW','APPROVED'].includes(selected.status) ? {prescription_verified:verified} : {}),
      })
      setOrders(list => list.map(order => order.id === updated.id ? updated : order))
      setSelected(updated)
    } catch (err) {setError(err.message)}
    finally {setBusy(false)}
  }

  return <div className={'workspace '+(small?'rail-small':'')}>
    <header className="workspace-head">{toggle}<Brand/><span className="head-label">Pharmacy desk</span><span className="ml-auto">{pharmacy?.name}</span><Logout/></header>
    <main className="workspace-grid">
      <aside className="rail"><div className="rail-store"><span className="tile-icon"><Store size={20}/></span><strong className="rail-title">{pharmacy?.name}</strong></div>
        <p className="rail-label">WORKSPACE</p>{views.map(([Icon,name]) => <button className={'rail-link ' + (view === name ? 'current' : '')} aria-current={view === name ? 'page' : undefined} key={name} title={name} aria-label={name} onClick={() => navigate(name)}><Icon size={18}/>{name}</button>)}
      </aside>
      <section className="desk">
        <div className="section-head"><div><p className="eyebrow">PHARMACY DESK</p><h1>{view === 'Overview' ? 'Pharmacy overview' : view}</h1><p>{pharmacy ? pharmacy.name + ' · ' + pharmacy.city : 'Manage orders and browse the medicine catalog.'}</p></div>
        {['Overview','Orders','Prescriptions'].includes(view) && <button className="button quiet" disabled={!pharmacyId || busy} onClick={refresh}><RefreshCw size={17}/> Refresh</button>}</div>
        {view==='Prescriptions'&&pharmacy&&<Prescriptions id={pharmacy.id} pharmacy/>}
        {error && <p className="error" role="alert">{error}</p>}
        {['Overview','Orders','Prescriptions'].includes(view) && <label className="search queue-search"><Search size={18}/><input aria-label="Search queue" value={queueSearch} onChange={e=>setQueueSearch(e.target.value)} placeholder="Search orders, medicines or patients"/></label>}
        {view === 'Overview' && <div className="metrics">{stats.map(([Icon,label,count],index) => <article className={'metric tone-' + index} key={label}><span className="tile-icon"><Icon size={21}/></span><strong>{count}</strong><span>{label}</span></article>)}</div>}
        {view === 'Overview' && focus && <div className="review-grid"><section className="panel desk-panel"><h2>Order queue</h2>{visible.slice(0,7).map(o=><button key={o.id} className={'queue-ticket '+(focus.id===o.id?'chosen':'')} onClick={()=>setFocusId(o.id)}><strong>{o.order_number}</strong><small>{elders.find(e=>e.id===o.elder_id)?.name}</small><span>{statusLabel(o.status)} · {money.format(o.total_amount_inr)}</span></button>)}</section>
        <section className="panel desk-panel"><small>ORDER DETAILS</small><h2>{focus.order_number}</h2><p>{elders.find(e=>e.id===focus.elder_id)?.name}</p>{focus.items.map(i=><div className="data-row" key={i.id}><b>{i.medicine_name}</b><span>× {i.quantity}</span></div>)}<div className="data-row"><span>Total</span><b>{money.format(focus.total_amount_inr)}</b></div><button className="button dark" onClick={()=>openOrder(focus)}>Review order</button></section>
        <section className="panel desk-panel"><small>DISPENSING CHECKS</small><h2>Pharmacist review</h2><p>{focus.requires_prescription ? (focus.prescription_verified?'Prescription marked verified':'Prescription verification required'):'No prescription flag on this order'}</p><hr/><p>{focus.has_pending_changes?'Customer approval pending':'No pending substitutions'}</p><hr/><p>{pharmacy?.license_number}</p></section></div>}
        {['Overview','Orders','Prescriptions'].includes(view) ? <section className="panel desk-panel"><div className="section-head"><h2>{view === 'Overview' ? 'Recent orders' : view === 'Prescriptions' ? 'Orders requiring a prescription' : 'All orders'}</h2>{view === 'Overview' ? <button className="button quiet" onClick={() => navigate('Orders')}>All orders <ArrowRight size={16}/></button> : <select aria-label="Filter by status" value={filter} onChange={event => setFilter(event.target.value)}><option value="">All statuses</option>{[...new Set(placed.map(o => o.status))].map(s => <option value={s} key={s}>{statusLabel(s)}</option>)}</select>}</div>
          {busy && <p role="status">Loading orders…</p>}
          {!busy && !visible.length && <p className="empty">No matching orders.</p>}
          {!!visible.length && <div className="table-scroll"><table><thead><tr><th>Order</th><th>Customer</th><th>Medicines</th><th>Total</th><th>Status</th></tr></thead><tbody>{(view === 'Overview' ? visible.slice(0,6) : visible).map(o => <tr key={o.id}><td><button className="table-link" onClick={() => openOrder(o)}>{o.order_number}</button></td><td>{elders.find(e => e.id === o.elder_id)?.name || 'Customer ' + o.elder_id}</td><td>{o.items.map(i => i.medicine_name).join(', ')}</td><td>{money.format(o.total_amount_inr)}</td><td><span className="status">{statusLabel(o.status)}</span></td></tr>)}</tbody></table></div>}
        </section> : !['Catalog','Price comparison'].includes(view) ? (pharmacy && <Operations key={view+pharmacy.id} view={view} pharmacy={pharmacy} orders={orders}/>) : <section className="panel desk-panel">
          <label className="search"><Search size={18}/><input aria-label="Search medicines" placeholder="Search by medicine or generic name…" value={query} onChange={event => {quoteRequest.current++;setQuotes(null);setQuery(event.target.value)}}/></label>
          {catalogError && <p className="error" role="alert">{catalogError}</p>}{catalogBusy && <p role="status">Loading medicines…</p>}
          {quotes && <div className="quotes"><h2>Pharmacy quotes</h2>{quotes.length ? quotes.map(q => <div className="sheet-row" key={q.pharmacy_id}><span>{q.pharmacy_name}</span><strong>{money.format(q.total_inr)}</strong></div>) : <p>No quotes available.</p>}</div>}
          {!catalogBusy && !catalog.length && <p className="empty">No matching medicines.</p>}
          {catalog.map(m => <div className="sheet-row" key={m.id}><div><strong>{m.name}</strong><p>{m.generic_name} · {m.in_stock ? 'In stock' : 'Out of stock'}</p></div><span>{money.format(m.price_inr)}</span>{view === 'Price comparison' && <button className="button quiet" onClick={() => compare(m)}>Compare</button>}</div>)}
        </section>}
      </section>
    </main>
    {pharmacy&&<Advisor pharmacy={pharmacy} view={view} navigate={navigate}/>}
    <dialog ref={dialog} className="sheet"><div className="section-head"><h2>{selected?.order_number}</h2><button className="button quiet" onClick={() => dialog.current.close()}>Close</button></div>
      {selected && <><p className="status">{statusLabel(selected.status)}</p>{selected.items.map(i => <div className="sheet-row" key={i.id}><strong>{i.medicine_name} × {i.quantity}</strong><span>{money.format(i.line_total_inr)}</span></div>)}
      {selected.status === 'CHANGES_PROPOSED' && <p>Waiting for customer approval of the proposed change.</p>}
      {selected.requires_prescription && ['PLACED','UNDER_REVIEW','APPROVED'].includes(selected.status) && <label className="check"><input type="checkbox" checked={verified} onChange={event => setVerified(event.target.checked)}/> I have verified the prescription.</label>}
      {selected.status === 'OUT_FOR_DELIVERY' && <div className="captain-link">
        {captainLink ? <label className="field">Send this link to the captain<input readOnly value={captainLink} onFocus={event => event.currentTarget.select()}/></label> : <button className="button quiet" disabled={busy} onClick={createCaptainLink}>Create captain link</button>}
      </div>}
      {actions[selected.status] && <button className="button primary mt-4" disabled={busy || (actions[selected.status] === 'accept' && selected.requires_prescription && !verified)} onClick={advance}>{labels[selected.status]}</button>}</>}
      {error && <p className="error" role="alert">{error}</p>}
    </dialog>
  </div>
}
