import {Prescriptions as SharedDocuments} from '../prescriptions'
import React, {useEffect, useMemo, useRef, useState} from 'react'
import {AlertTriangle, ArrowDownUp, CalendarClock, Check, ChevronRight, CircleCheck, Clock3, FileText, HeartHandshake, MapPin, Minus, PanelRightClose, Pill, Plus, RefreshCw, ShieldAlert, ShieldCheck, Store, Truck, Upload, UsersRound, Wallet, X} from 'lucide-react'
import {apiDelete, apiGet, apiPatch, apiPost, apiPut, errorMessage, formatDate, formatTime, money, moneyExact, statusLabel} from '../api'
import {Button, ConfirmDialog, DemoTag, EmptyState, ErrorState, Field, LoadingState, Panel, Select, StatusPill, useAsync, useDebounced, useToast} from '../components/ui'

const SORTS = [
  {value: 'total', label: 'Lowest total payable'},
  {value: 'medicine', label: 'Lowest medicine price'},
  {value: 'distance', label: 'Nearest pharmacy'},
  {value: 'eta', label: 'Fastest delivery'},
]

function quoteFacts(quote, pharmacies) {
  const pharmacy = pharmacies.find(item => String(item.id) === String(quote.pharmacy_id))
  const distance = Number(quote.distance_km ?? pharmacy?.distance_km ?? 1.2)
  const medicine = quote.items?.reduce((sum, item) => sum + Number(item.line_total_inr || 0), 0) || quote.total_inr || 0
  return {
    ...quote,
    distance,
    medicinePrice: medicine,
    deliveryFee: Math.round(distance * 5 * 100) / 100,
    totalPayable: Math.round((medicine + distance * 5) * 100) / 100,
    eta: Math.round(20 + distance * 8),
    availability: 'In stock at this pharmacy',
    unitPrice: quote.items?.[0]?.unit_price_inr ?? medicine,
    quantity: quote.items?.[0]?.quantity ?? 1,
    pharmacistName: quote.pharmacist_name || pharmacy?.pharmacist_name || 'Not listed',
    licenseNumber: quote.license_number || pharmacy?.license_number || 'Not listed',
    address: quote.address || pharmacy?.address || 'Not listed',
    phone: quote.phone || pharmacy?.phone || 'Not listed',
    verified: pharmacy?.is_verified ?? true,
  }
}

function medicineSource(medicine) {
  if (String(medicine?.code || '').startsWith('NDC-')) return 'Seeded NDC demo catalog'
  if (String(medicine?.code || '').startsWith('MED-')) return 'Seeded schedule catalog'
  return 'Seeded demo catalog'
}

function strengthLabel(medicine) {
  const match = String(medicine?.name || '').match(/\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|units?)/i)
  return match ? match[0] : 'As labelled in product name'
}

export function MedicineBoxPanel({elderId, boxRevision = 0}) {
  const [revision, setRevision] = useState(0)
  const [change, setChange] = useState(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const elder = useAsync(`/users/elders/${elderId}`, {dependencies: [revision, boxRevision]})
  const workspace = useAsync(`/workspace/customer/${elderId}`, {dependencies: [revision, boxRevision]})
  const meds = elder.data?.usual_medicines || []
  const routines = workspace.data?.routines || []
  const nextReminder = code => routines.find(routine => routine.code === code)
  async function save() {
    if (!change) return
    setBusy(true); setMessage('')
    try {
      await apiPost(`/workspace/customer/${elderId}/medicines`, {
        code: change.code, action: change.action, quantity: Number(change.quantity), approved: true,
      })
      setRevision(value => value + 1)
      setChange(null)
      setMessage('Recorded quantity updated.')
    } catch (err) { setMessage(errorMessage(err)) }
    finally { setBusy(false) }
  }
  async function recordTodayIntake() {
    setBusy(true); setMessage('')
    try {
      const result = await apiPut(`/workspace/customer/${elderId}/intake`, {quantity: 1, note: "Took today's doses from medicine box"})
      setRevision(value => value + 1)
      setMessage(result?.updated?.length ? `Recorded today's intake (${result.updated.length} medicines updated).` : 'No active stock available to deduct.')
    } catch (err) { setMessage(errorMessage(err)) }
    finally { setBusy(false) }
  }
  if (elder.loading || workspace.loading) return <LoadingState label="Reading your medicine box…"/>
  if (elder.error || workspace.error) return <ErrorState message={elder.error || workspace.error} onRetry={() => {elder.reload();workspace.reload()}}/>
  return <Panel title="Your medicines" subtitle="Recorded quantities — not a check of your physical stock."
    actions={meds.length > 0 && <Button size="sm" variant="primary" disabled={busy} onClick={recordTodayIntake}><Check size={14}/> Took today’s doses</Button>}>
    <DemoTag label="Seeded demo records"/>
    {message && <p className="inline-note" role="status">{message}</p>}
    {!meds.length ? <EmptyState icon={Pill} title="No medicines recorded" description="Ask Sahayak to add a medicine to your box."/> : <div className="panel-list">
      {meds.map(med => <article className="list-item" key={med.id}>
        <div className="list-item-head"><strong>{med.medicine_name}</strong><StatusPill value={med.remaining_tablets <= 3 ? 'low stock' : 'recorded'} tone={med.remaining_tablets <= 3 ? 'amber' : 'green'}/></div>
        <dl className="detail-grid">
          <div><dt>Recorded quantity</dt><dd>{med.remaining_tablets} {med.unit_label}</dd></div>
          <div><dt>Last updated</dt><dd>{med.last_purchased_days_ago} days since purchase</dd></div>
          <div><dt>Next reminder</dt><dd>{nextReminder(med.medicine_code)?.at || 'Not scheduled'}</dd></div>
          <div><dt>Verified by pharmacist</dt><dd>{med.verified_by_pharmacist ? 'Yes' : 'Pending'}</dd></div>
        </dl>
        <div className="row-actions">
          <Button size="sm" onClick={() => setChange({code: med.medicine_code, action: 'Taken', quantity: 1})}><Minus size={14}/> Taken</Button>
          <Button size="sm" onClick={() => setChange({code: med.medicine_code, action: 'Add', quantity: 1})}><Plus size={14}/> Refill</Button>
          <Button size="sm" variant="ghost" onClick={() => setChange({code: med.medicine_code, action: 'Remove', quantity: 1})}>Remove</Button>
        </div>
      </article>)}
    </div>}
    <ConfirmDialog open={Boolean(change)} title="Update recorded quantity" description="This changes the quantity Sahayak has on record. Confirm only after checking your medicines."
      confirmLabel="Update record" busy={busy} onClose={() => setChange(null)} onConfirm={save}
      details={change && <><span>{change.code}</span><strong>{change.action} · {change.quantity} unit</strong></>}/>
  </Panel>
}

export function MedicineSearchPanel({initialCode, initialQuery, pharmacyId, onOrder}) {
  const [query, setQuery] = useState(initialQuery || '')
  const [selected, setSelected] = useState(null)
  const [sort, setSort] = useState('total')
  const [stockOnly, setStockOnly] = useState(false)
  const [deliveryOnly, setDeliveryOnly] = useState(false)
  const [busy, setBusy] = useState(false)
  const debounced = useDebounced(query, 300)
  const pharmacies = useAsync('/users/pharmacies')
  const catalog = useAsync(debounced ? `/catalog/medicines?q=${encodeURIComponent(debounced)}&include_blocked=false` : null)
  const quotes = useAsync(selected ? `/catalog/compare?codes=${encodeURIComponent(selected.code)}` : null)
  const toast = useToast()
  useEffect(() => {
    if (initialQuery !== undefined && initialQuery !== null) {
      setQuery(initialQuery)
      setSelected(null)
    }
  }, [initialQuery])
  useEffect(() => {
    if (!initialCode) return
    apiGet(`/catalog/medicines/${encodeURIComponent(initialCode)}`).then(setSelected).catch(err => toast(errorMessage(err), 'error'))
  }, [initialCode])
  const rows = useMemo(() => {
    if (!quotes.data) return []
    let list = (quotes.data.quotes || []).map(quote => quoteFacts(quote, pharmacies.data || []))
    if (stockOnly) list = list.filter(quote => quote.items?.some(item => item.line_total_inr > 0))
    if (deliveryOnly) list = list.filter(quote => quote.distance <= 6)
    const value = {
      total: quote => quote.totalPayable,
      medicine: quote => quote.medicinePrice,
      distance: quote => quote.distance,
      eta: quote => quote.eta,
    }[sort]
    return [...list].sort((a, b) => value(a) - value(b))
  }, [quotes.data, pharmacies.data, stockOnly, deliveryOnly, sort])
  const medicineLowest = rows.length ? Math.min(...rows.map(row => row.medicinePrice)) : 0
  const totalLowest = rows.length ? Math.min(...rows.map(row => row.totalPayable)) : 0
  const nearest = rows.length ? rows.reduce((best, row) => (row.distance < best.distance ? row : best)) : null
  return <Panel title="Medicine details & nearby prices" subtitle="Search the seeded catalog, then compare recorded pharmacy quotes.">
    <DemoTag label="Synthetic prices and stock"/>
    <label className="search"><input aria-label="Search medicines" value={query} onChange={event => {setQuery(event.target.value);setSelected(null)}} placeholder="Search medicine or generic name…"/></label>
    {catalog.loading && <LoadingState label="Searching…"/>}
    {catalog.error && <ErrorState message={catalog.error} onRetry={catalog.reload}/>}
    {!catalog.loading && debounced && !catalog.data?.length && <EmptyState title="No medicine matched" description="Try a brand or generic name from the catalog."/>}
    {catalog.data?.length > 0 && <div className="search-results" role="list">
      {catalog.data.slice(0, 8).map(med => <button key={med.id} onClick={() => setSelected(med)} role="listitem">
        <span><strong>{med.name}</strong><small>{med.generic_name} · {med.schedule}</small></span><span>{money.format(med.price_inr)}</span>
      </button>)}
    </div>}
    {selected && <div className="selected-medicine">
      <h3>{selected.name}</h3>
      <p className="fine-print">{selected.code} · {selected.schedule}</p>
      <dl className="detail-grid">
        <div><dt>Strength</dt><dd>{strengthLabel(selected)}</dd></div>
        <div><dt>Form</dt><dd>{selected.category || 'As labelled'}</dd></div>
        <div><dt>Composition</dt><dd>{selected.generic_name}</dd></div>
        <div><dt>Pack size</dt><dd>{selected.unit_label || 'Not supplied'}</dd></div>
        <div><dt>Rx requirement</dt><dd>{selected.requires_prescription ? 'Prescription required' : 'Not required'}</dd></div>
        <div><dt>Source</dt><dd>{medicineSource(selected)}</dd></div>
        <div><dt>Last updated</dt><dd>Not exposed by catalog API</dd></div>
        <div><dt>Catalog price</dt><dd>{moneyExact.format(selected.price_inr)}</dd></div>
      </dl>
      {selected.policy_message && <p className="inline-note">{selected.policy_message}</p>}
      {quotes.loading && <LoadingState label="Comparing nearby pharmacies…"/>}
      {quotes.error && <ErrorState message={quotes.error} onRetry={quotes.reload}/>}
      {!quotes.loading && !rows.length && <EmptyState icon={Store} title="No nearby quotes" description="No pharmacy has recorded a price for this medicine."/>}
      {rows.length > 0 && <>
        <div className="filter-row">
          <Select aria-label="Sort pharmacies" value={sort} onChange={event => setSort(event.target.value)} options={SORTS}/>
          <label className="check-row"><input type="checkbox" checked={stockOnly} onChange={event => setStockOnly(event.target.checked)}/> In stock</label>
          <label className="check-row"><input type="checkbox" checked={deliveryOnly} onChange={event => setDeliveryOnly(event.target.checked)}/> Delivery</label>
        </div>
        <div className="comparison-summary">
          <span>Lowest medicine price <strong>{moneyExact.format(medicineLowest)}</strong></span>
          <span>Estimated total payable <strong>{moneyExact.format(totalLowest)}</strong></span>
          {nearest && <span>Nearest pharmacy <strong>{nearest.pharmacy_name} · {nearest.distance.toFixed(1)} km</strong></span>}
        </div>
        <div className="quote-list">{rows.map(quote => <article className={`quote-card ${quote.totalPayable === totalLowest ? 'best-total' : ''}`} key={quote.pharmacy_id}>
          <div className="quote-head"><Store size={17}/><strong>{quote.pharmacy_name}</strong><span>{quote.distance.toFixed(1)} km</span></div>
          <div className="quote-detail"><span>Availability</span><b className="good-text">{quote.availability}</b></div>
          <div className="quote-detail"><span>Medicine · {quote.quantity} × {moneyExact.format(quote.unitPrice)}</span><b>{moneyExact.format(quote.medicinePrice)}</b></div>
          <div className="quote-detail"><span>Medicine subtotal (API)</span><b>{moneyExact.format(quote.total_inr)}</b></div>
          <div className="quote-detail"><span>Delivery (demo estimate)</span><b>{moneyExact.format(quote.deliveryFee)}</b></div>
          <div className="quote-total"><span>Estimated total payable</span><strong>{moneyExact.format(quote.totalPayable)}</strong></div>
          <div className="quote-meta"><span>{quote.eta} min ETA · synthetic</span><span>{quote.verified ? 'Verified licence' : 'Verification pending'}</span></div>
          <details className="quote-details">
            <summary>Pharmacy details</summary>
            <dl className="detail-grid">
              <div><dt>Pharmacist</dt><dd>{quote.pharmacistName}</dd></div>
              <div><dt>Licence</dt><dd>{quote.licenseNumber}</dd></div>
              <div><dt>Address</dt><dd>{quote.address}</dd></div>
              <div><dt>Phone</dt><dd>{quote.phone}</dd></div>
            </dl>
          </details>
          <Button size="sm" variant={quote.totalPayable === totalLowest ? 'primary' : 'secondary'} onClick={() => onOrder?.({medicine: selected, quote})}>Choose this pharmacy</Button>
        </article>)}</div>
        <small className="fine-print">Prices, stock and distances are recorded demo data. Delivery fee and ETA are synthetic estimates, not live quotes.</small>
      </>}
    </div>}
    {busy && <p role="status">Preparing order…</p>}
  </Panel>
}

export function OrderPreviewPanel({order, elderId, pending, onConfirm, onCancel, onOrderUpdated, busy}) {
  const pharmacy = useAsync(order?.pharmacy_id ? `/users/pharmacies` : null)
  const store = (pharmacy.data || []).find(item => String(item.id) === String(order?.pharmacy_id))
  const [expired, setExpired] = useState(false)
  const [paymentMethod, setPaymentMethod] = useState(order?.payment_method || 'CASH_ON_DELIVERY')
  const [savingPayment, setSavingPayment] = useState(false)
  useEffect(() => {
    if (order?.payment_method) setPaymentMethod(order.payment_method)
  }, [order?.id, order?.payment_method])
  async function changePayment(nextMethod) {
    if (!order?.id) return
    setPaymentMethod(nextMethod)
    setSavingPayment(true)
    try {
      const updated = await apiPatch(`/orders/${order.id}`, {payment_method: nextMethod})
      onOrderUpdated?.(updated)
    } catch { /* fallback kept on confirm */ }
    finally { setSavingPayment(false) }
  }
  useEffect(() => {
    if (!pending?.expiresAt) return undefined
    const timer = setInterval(() => setExpired(Date.now() > new Date(pending.expiresAt).getTime()), 1000)
    return () => clearInterval(timer)
  }, [pending?.expiresAt])
  if (!order) return <Panel title="Order preview"><EmptyState icon={Wallet} title="No draft to review" description="Ask Sahayak for a medicine to prepare a draft order."/></Panel>
  return <Panel title="Review your order" subtitle="Nothing is placed until you confirm these details.">
    <div className="order-id"><span>{order.order_number}</span><StatusPill value={order.status}/></div>
    {pending && <div className={`pending-banner ${expired ? 'expired' : ''}`}><Clock3 size={16}/><span>{expired ? 'This confirmation expired. Ask again to refresh.' : `Confirmation expires in ${Math.max(0, Math.ceil((new Date(pending.expiresAt) - Date.now()) / 1000))}s`}</span></div>}
    <div className="order-lines">{order.items.map(item => <div className="order-line" key={item.id}>
      <span><strong>{item.medicine_name}</strong><small>{item.schedule} · {item.unit_label}</small></span>
      <span>× {item.quantity}</span><b>{moneyExact.format(item.line_total_inr)}</b>
    </div>)}</div>
    <dl className="detail-grid">
      <div><dt>Pharmacy</dt><dd>{store?.name || `Pharmacy ${order.pharmacy_id}`}</dd></div>
      <div><dt>Delivery address</dt><dd>{order.delivery_address || 'Saved address (confirm with voice)'}</dd></div>
      <div><dt>Payment (on delivery)</dt><dd><Select aria-label="Payment method" disabled={savingPayment || busy} value={paymentMethod} onChange={event => changePayment(event.target.value)} options={[{value: 'CASH_ON_DELIVERY', label: 'Cash on Delivery'}, {value: 'UPI_ON_DELIVERY', label: 'UPI on Delivery'}]}/></dd></div>
      <div><dt>Prescription</dt><dd>{order.requires_prescription ? (order.prescription_verified ? 'Verified' : 'Pharmacist review required') : 'Not required'}</dd></div>
    </dl>
    <div className="order-total"><span>Total payable</span><strong>{moneyExact.format(order.total_amount_inr)}</strong></div>
    {order.has_pending_changes && <div className="inline-warning"><AlertTriangle size={16}/> A pharmacist-proposed change is awaiting your approval.</div>}
    <div className="panel-actions end"><Button onClick={onCancel}>Cancel draft</Button><Button variant="primary" disabled={busy || expired || savingPayment} onClick={() => onConfirm?.(paymentMethod)}><Check size={16}/> Confirm order</Button></div>
    <small className="fine-print">Voice alone never places an order. This confirmation is bound to one draft and one idempotency key.</small>
  </Panel>
}

export function PrescriptionViewer({elderId}) { return <SharedDocuments id={elderId}/> }

export function ReminderPanel({elderId}) {
  const [revision, setRevision] = useState(0)
  const [form, setForm] = useState({code: '', at: '08:00', quantity: 1})
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [confirm, setConfirm] = useState(null)
  const elder = useAsync(`/users/elders/${elderId}`, {dependencies: [revision]})
  const workspace = useAsync(`/workspace/customer/${elderId}`, {dependencies: [revision]})
  const meds = elder.data?.usual_medicines || []
  async function save() {
    if (!form.code) return
    setBusy(true)
    try {
      await apiPost(`/workspace/customer/${elderId}/routines`, {...form, quantity: Number(form.quantity)})
      setRevision(value => value + 1)
      setMessage('Reminder saved.')
    } catch (err) { setMessage(errorMessage(err)) }
    finally { setBusy(false) }
  }
  async function remove() {
    if (!confirm) return
    setBusy(true)
    try {
      await apiDelete(`/workspace/customer/${elderId}/routines/${confirm.id}`)
      setRevision(value => value + 1)
      setConfirm(null)
    } catch (err) { setMessage(errorMessage(err)) }
    finally { setBusy(false) }
  }
  async function record(routine, action) {
    setBusy(true)
    try {
      const med = meds.find(item => item.medicine_code === routine.code)
      if (action === 'Taken' && med) {
        await apiPost(`/workspace/customer/${elderId}/medicines`, {code: routine.code, action: 'Taken', quantity: routine.quantity, approved: true})
      }
      await apiPost(`/workspace/customer/${elderId}/notes`, {kind: action, description: `${med?.medicine_name || routine.code} · ${routine.at}`})
      setRevision(value => value + 1)
      setMessage(`${action} recorded at ${formatTime(new Date())}.`)
    } catch (err) { setMessage(errorMessage(err)) }
    finally { setBusy(false) }
  }
  if (elder.loading || workspace.loading) return <LoadingState label="Loading reminders…"/>
  if (elder.error || workspace.error) return <ErrorState message={elder.error || workspace.error}/>
  return <Panel title="Medicine reminders" subtitle={`Times shown in ${Intl.DateTimeFormat().resolvedOptions().timeZone}`}>
    {message && <p className="inline-note" role="status">{message}</p>}
    <div className="form-row">
      <Field label="Medicine"><Select value={form.code} onChange={event => setForm({...form, code: event.target.value})} options={[{value: '', label: 'Choose a medicine'}, ...meds.map(med => ({value: med.medicine_code, label: med.medicine_name}))]}/></Field>
      <Field label="Local time"><input type="time" value={form.at} onChange={event => setForm({...form, at: event.target.value})}/></Field>
      <Field label="Units"><input type="number" min={1} max={99} value={form.quantity} onChange={event => setForm({...form, quantity: event.target.value})}/></Field>
      <Button variant="primary" disabled={busy || !form.code} onClick={save}><Plus size={15}/> Save</Button>
    </div>
    {!workspace.data?.routines?.length && <EmptyState icon={CalendarClock} title="No reminders yet" description="Add a recurring local time for a medicine in your box."/>}
    <div className="panel-list">{workspace.data?.routines?.map(routine => <article className="list-item" key={routine.id}>
      <div className="list-item-head"><strong>{routine.at}</strong><span>{meds.find(med => med.medicine_code === routine.code)?.medicine_name || routine.code}</span></div>
      <small>{routine.quantity} units · daily</small>
      <div className="row-actions">
        <Button size="sm" onClick={() => record(routine, 'Taken')}><Check size={14}/> Taken</Button>
        <Button size="sm" onClick={() => record(routine, 'Skipped')}>Skipped</Button>
        <Button size="sm" variant="ghost" onClick={() => setConfirm(routine)}><X size={14}/> Delete</Button>
      </div>
    </article>)}</div>
    <h3 className="subheading">History</h3>
    <div className="history-rows">{workspace.data?.entries?.slice(0, 12).map(entry => <div key={entry.id}><span>{entry.kind} · {entry.description}</span><small>{formatDate(entry.created_at)}</small></div>)}</div>
    <ConfirmDialog open={Boolean(confirm)} title="Delete this reminder?" description="The recurring time will be removed. History remains."
      confirmLabel="Delete reminder" danger busy={busy} onClose={() => setConfirm(null)} onConfirm={remove}/>
  </Panel>
}

export function OrderTrackingPanel({elderId, orderId}) {
  const [revision, setRevision] = useState(0)
  const orders = useAsync(`/orders?elder_id=${elderId}`, {dependencies: [revision]})
  const pharmacies = useAsync('/users/pharmacies')
  const order = orders.data?.find(item => String(item.id) === String(orderId)) || orders.data?.[0]
  const store = (pharmacies.data || []).find(item => String(item.id) === String(order?.pharmacy_id))
  const timeline = ['DRAFT', 'PLACED', 'PENDING_PHARMACIST_REVIEW', 'AWAITING_CUSTOMER_CONFIRMATION', 'ACCEPTED', 'PREPARING', 'READY_FOR_DISPATCH', 'OUT_FOR_DELIVERY', 'DELIVERED']
  const currentIndex = order ? timeline.indexOf(order.status) : -1
  const effectiveIndex = order?.status === 'UNDER_REVIEW' ? 1 : order?.status === 'CHANGES_PROPOSED' ? 2 : currentIndex
  useEffect(() => {
    const timer = setInterval(() => setRevision(value => value + 1), 6000)
    return () => clearInterval(timer)
  }, [])
  if (orders.loading) return <LoadingState label="Checking order status…"/>
  if (orders.error) return <ErrorState message={orders.error} onRetry={orders.reload}/>
  if (!order) return <EmptyState icon={Truck} title="No orders yet" description="Ask Sahayak to prepare a medicine order."/>
  return <Panel title="Order tracking" subtitle={`${order.order_number} · updated ${formatTime(order.updated_at)}`}>
    <div className="tracking-head"><StatusPill value={order.status}/><span>{moneyExact.format(order.total_amount_inr)}</span></div>
    <ol className="timeline">{timeline.map((state, index) => <li key={state} className={index <= effectiveIndex ? 'done' : ''}>
      <span className="timeline-dot">{index <= effectiveIndex ? <Check size={12}/> : null}</span><span>{statusLabel(state)}</span>
    </li>)}</ol>
    {['REJECTED', 'CANCELLED'].includes(order.status) && <div className="inline-warning"><AlertTriangle size={16}/> {order.status === 'REJECTED' ? `Rejected: ${order.rejection_reason || 'Pharmacy could not fulfil this order.'}` : 'This order was cancelled.'}</div>}
    <h3 className="subheading">Items</h3>
    {order.items.map(item => <div className="order-line" key={item.id}><span><strong>{item.medicine_name}</strong><small>{item.schedule}</small></span><span>× {item.quantity}</span><b>{moneyExact.format(item.line_total_inr)}</b></div>)}
    <dl className="detail-grid">
      <div><dt>ETA</dt><dd>{order.eta_minutes ? `${order.eta_minutes} minutes (demo)` : 'Not available yet'}</dd></div>
      <div><dt>Delivery captain</dt><dd>{order.delivery_captain || 'Not assigned'}</dd></div>
      <div><dt>Pharmacy</dt><dd>{store?.name || `Pharmacy ${order.pharmacy_id}`}</dd></div>
      <div><dt>Pharmacy contact</dt><dd>{store?.phone || 'Not available'}</dd></div>
    </dl>
    <div className="panel-actions end"><Button size="sm" onClick={() => setRevision(value => value + 1)}><RefreshCw size={14}/> Refresh status</Button></div>
  </Panel>
}

export function FamilySharingPanel({elderId}) {
  const elder = useAsync(`/users/elders/${elderId}`)
  if (elder.loading) return <LoadingState/>
  if (elder.error) return <ErrorState message={elder.error}/>
  return <Panel title="Family connectivity" subtitle="Access is consent-linked and can be withdrawn by the pharmacy.">
    {!elder.data?.family_members?.length && <EmptyState icon={UsersRound} title="No linked caregivers" description="Only explicitly consented family members can see orders or approve changes."/>}
    <div className="panel-list">{elder.data?.family_members?.map(member => <article className="list-item" key={member.id}>
      <div className="list-item-head"><strong>{member.name}</strong><StatusPill value={member.consent_verified ? 'consent verified' : 'consent pending'} tone={member.consent_verified ? 'green' : 'amber'}/></div>
      <dl className="detail-grid"><div><dt>Relationship</dt><dd>{member.relationship_label}</dd></div><div><dt>Can approve changes</dt><dd>{member.can_approve_changes ? 'Yes' : 'No'}</dd></div></dl>
    </article>)}</div>
  </Panel>
}

export function ErrorPanel({payload}) {
  const title = payload?.title || 'We couldn’t complete that'
  return <Panel title={title} subtitle={payload?.description || 'The assistant will stay available.'}>
    <div className="urgent-guidance">
      <HeartHandshake size={20}/>
      <div><strong>If this is an emergency</strong><p>Call your local emergency number or go to the nearest emergency department. Sahayak does not diagnose conditions or replace qualified medical advice.</p></div>
    </div>
    {payload?.detail && <p className="inline-warning"><ShieldAlert size={15}/> {payload.detail}</p>}
  </Panel>
}

export function PanelHost({panel, context, onClose, onMinimize, onToggleSize, expanded = false, onPrefs, onConfirmPending, pendingBusy}) {
  if (!panel) return null
  const common = {elderId: context.elderId, pharmacyId: context.pharmacyId}
  let body
  switch (panel.type) {
    case 'MedicineBoxPanel': body = <MedicineBoxPanel {...common} boxRevision={context.boxRevision}/>; break
    case 'MedicineSearchPanel': body = <MedicineSearchPanel {...common} initialCode={panel.payload?.code} initialQuery={panel.payload?.query} onOrder={context.onChooseQuote}/>; break
    case 'OrderPreviewPanel': body = <OrderPreviewPanel {...common} order={panel.payload?.order} pending={context.pending} busy={pendingBusy} onConfirm={onConfirmPending} onCancel={context.onCancelDraft} onOrderUpdated={context.onOrderUpdated}/>; break
    case 'PrescriptionViewer': body = <PrescriptionViewer {...common}/>; break
    case 'ReminderPanel': body = <ReminderPanel {...common}/>; break
    case 'OrderTrackingPanel': body = <OrderTrackingPanel {...common} orderId={panel.payload?.orderId}/>; break
    case 'FamilySharingPanel': body = <FamilySharingPanel {...common}/>; break
    case 'ErrorPanel': body = <ErrorPanel payload={panel.payload}/>; break
    default: body = <Panel title={panel.title || 'Assistant result'}><p>{panel.payload?.text || 'No details are available.'}</p></Panel>
  }
  return <div className="context-panel-inner">
    <div className="context-panel-head">
      <div><span className="eyebrow">ASSISTANT RESULT</span><h2>{panel.title || 'Details'}</h2></div>
      <div className="panel-controls">
        {onToggleSize && <button aria-label={expanded ? 'Narrow panel' : 'Widen panel'} title={expanded ? 'Narrow panel' : 'Widen panel'} onClick={onToggleSize}><PanelRightClose size={15}/></button>}
        <button aria-label="Minimize panel" title="Minimize" onClick={onMinimize}><Minus size={17}/></button>
        <button aria-label="Close panel" title="Close" onClick={onClose}><X size={17}/></button>
      </div>
    </div>
    {body}
  </div>
}
