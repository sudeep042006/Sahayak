import {Prescriptions as SharedImages} from '../prescriptions'
import React, {useEffect, useMemo, useState} from 'react'
import {AlertTriangle, ArrowRight, BadgeCheck, Bell, Boxes, CalendarClock, Check, ChevronRight, ClipboardCheck, Clock3, FileText, Filter, History, MapPin, PackageCheck, Pencil, Pill, Plus, RefreshCw, Search, Settings2, ShieldAlert, Store, Trash2, TrendingUp, Truck, UserRound, UsersRound, Wallet, X} from 'lucide-react'
import {apiGet, apiPatch, apiPost, errorMessage, formatDate, formatTime, money, moneyExact, statusLabel} from '../api'
import {Button, ConfirmDialog, DataTable, DemoTag, EmptyState, ErrorState, Field, IconButton, LoadingState, Modal, Paginator, Select, Sparkline, StatusPill, useAsync, useDebounced, useToast} from '../components/ui'
import {getPrefs, setPrefs} from '../session'
import {publishLocal} from '../transport'

const PAGE_TITLES = {
  dashboard: 'Workspace overview', orders: 'Orders & dispensing', prescriptions: 'Prescription desk',
  inventory: 'Inventory & batches', procurement: 'Procurement', 'pre-orders': 'Pre-orders',
  suppliers: 'Suppliers', policies: 'Policies', analytics: 'Analytics', settings: 'Settings',
}

function useOps(endpoint, deps = []) {
  return useAsync(endpoint, {dependencies: deps})
}

function PageHeader({page, description, actions, demo = true}) {
  return <div className="page-header">
    <div><span className="eyebrow">{PAGE_TITLES[page] || 'WORKSPACE'}</span><h1>{PAGE_TITLES[page] || statusLabel(page)}</h1>{description && <p>{description}</p>}</div>
    <div className="page-header-actions">{demo && <DemoTag/>}{actions}</div>
  </div>
}

function useAction(toast, onDone) {
  const [confirm, setConfirm] = useState(null)
  const [busy, setBusy] = useState(false)
  async function run() {
    if (!confirm) return
    setBusy(true)
    try {
      const options = {idempotencyKey: confirm.idempotencyKey || crypto.randomUUID()}
      const result = confirm.execute
        ? await confirm.execute()
        : await apiPost(confirm.endpoint, confirm.body, options)
      publishLocal(confirm.event || 'ops.updated', {message: confirm.eventMessage || 'Record updated.', ...(result?.id ? {id: result.id} : {})}, {role: 'PHARMACIST', pharmacy_id: confirm.pharmacyId})
      toast(confirm.success || 'Saved successfully.')
      setConfirm(null)
      onDone?.(result)
      await confirm.onDone?.(result)
      return result
    } catch (err) {
      toast(errorMessage(err), 'error')
      return null
    } finally { setBusy(false) }
  }
  const dialog = <ConfirmDialog open={Boolean(confirm)} title={confirm?.title || 'Please confirm'} description={confirm?.description}
    confirmLabel={confirm?.confirmLabel || 'Confirm change'} danger={confirm?.danger} busy={busy}
    details={confirm?.details && <ul className="confirm-list">{confirm.details.map((line, index) => <li key={index}>{line}</li>)}</ul>}
    onClose={() => setConfirm(null)} onConfirm={run}/>
  return {confirm, setConfirm, busy, run, dialog}
}

// ---------------------------------------------------------------------------
// Dashboard
// ---------------------------------------------------------------------------

export function Dashboard({pid, onNavigate, revision, refresh}) {
  const overview = useOps(`/ops/pharmacies/${pid}/overview`, [revision])
  const {data, loading, error, reload} = overview
  if (loading) return <><PageHeader page="dashboard"/><LoadingState label="Reading your workspace…"/></>
  if (error) return <><PageHeader page="dashboard"/><ErrorState message={error} onRetry={reload}/></>
  const kpis = [
    ['New orders', data.kpi.new_orders, 'Need review', Bell, 'orders'],
    ['Pending prescriptions', data.kpi.pending_rx, 'Verification queue', FileText, 'prescriptions'],
    ['Awaiting confirmation', data.kpi.awaiting_confirmation, 'Customer response', Clock3, 'orders'],
    ['Ready for dispatch', data.kpi.ready_for_dispatch, 'Accepted orders', PackageCheck, 'orders'],
    ['Out for delivery', data.kpi.out_for_delivery, 'Live deliveries', Truck, 'orders'],
    ['Today’s recorded value', money.format(data.kpi.today_revenue_inr || 0), 'Demo orders', Wallet, 'analytics'],
    ['Low stock batches', data.kpi.low_stock, 'At or below 8 packs', Boxes, 'inventory'],
    ['Expiring batches', data.kpi.expiring_batches, 'Within 30 days', CalendarClock, 'inventory'],
  ]
  return <div className="page">
    <PageHeader page="dashboard" description="One view of what needs attention now. All records are synthetic demo data." actions={<Button icon={RefreshCw} onClick={refresh}>Refresh</Button>}/>
    <div className="kpi-grid">{kpis.map(([label, value, hint, Icon, route]) => <button className="kpi-card" key={label} onClick={() => onNavigate(route)}>
      <span className="kpi-icon"><Icon size={18}/></span><span className="kpi-label">{label}</span><strong>{value}</strong><small>{hint}</small>
    </button>)}</div>
    <div className="dashboard-grid">
      <section className="panel">
        <div className="panel-head"><div><h2>Recorded sales · last seven days</h2><p>Derived from order records in this pharmacy.</p></div><DemoTag label="Demo"/></div>
        <Sparkline data={data.sales_by_day} label="Seven-day recorded order value"/>
        <div className="spark-total"><span>Seven-day total</span><strong>{money.format(data.sales_by_day.reduce((sum, row) => sum + row.amount_inr, 0))}</strong></div>
      </section>
      <section className="panel">
        <div className="panel-head"><div><h2>Recent orders</h2><p>Latest activity across the order lifecycle.</p></div><Button size="sm" onClick={() => onNavigate('orders')}>Open queue <ChevronRight size={15}/></Button></div>
        {!data.recent_orders?.length && <EmptyState icon={ClipboardCheck} title="No orders yet" description="New customer orders will appear here."/>}
        <div className="compact-list">{data.recent_orders?.map(order => <button key={order.id} onClick={() => onNavigate('orders', order.id)}>
          <span><strong>{order.order_number}</strong><small>{statusLabel(order.source_channel)} · {formatTime(order.created_at)}</small></span>
          <StatusPill value={order.status}/><b>{money.format(order.total_amount_inr)}</b>
        </button>)}</div>
      </section>
      <section className="panel">
        <div className="panel-head"><div><h2>Prescription queue</h2><p>Documents with extracted fields pending review.</p></div><Button size="sm" onClick={() => onNavigate('prescriptions')}>Open desk <ChevronRight size={15}/></Button></div>
        {!data.rx_queue?.length && <EmptyState icon={FileText} title="Queue is clear" description="No prescriptions are waiting for verification."/>}
        <div className="compact-list">{data.rx_queue?.map(rx => <button key={rx.id} onClick={() => onNavigate('prescriptions', rx.id)}>
          <span><strong>{rx.reference}</strong><small>{rx.document_name} · {formatDate(rx.created_at)}</small></span><StatusPill value={rx.status}/>
        </button>)}</div>
      </section>
      <section className="panel">
        <div className="panel-head"><div><h2>Inventory alerts</h2><p>Low stock and upcoming expiries from batch records.</p></div><Button size="sm" onClick={() => onNavigate('inventory')}>Inspect stock <ChevronRight size={15}/></Button></div>
        {!data.inventory_alerts?.length && <EmptyState icon={Boxes} title="No alerts" description="No batches are low or expiring within 30 days."/>}
        <div className="compact-list">{data.inventory_alerts?.map(batch => <div key={`${batch.source}-${batch.id}`}>
          <span><strong>{batch.medicine_code}</strong><small>{batch.batch_number || '—'} · {batch.expiry_date || '—'}</small></span>
          <StatusPill value={batch.available_qty <= 8 ? 'low stock' : 'expiring'} tone="amber"/><b>{batch.available_qty ?? '—'}</b>
        </div>)}</div>
      </section>
      <section className="panel wide">
        <div className="panel-head"><div><h2>Pending procurement</h2><p>Purchase and pre-orders that have not reached stock receipt.</p></div><Button size="sm" onClick={() => onNavigate('procurement')}>Open procurement <ChevronRight size={15}/></Button></div>
        {!data.pending_procurement?.length && <EmptyState icon={Store} title="Nothing outstanding" description="No purchase orders need follow-up."/>}
        <div className="compact-list">{data.pending_procurement?.map(po => <div key={po.id}>
          <span><strong>{po.reference}</strong><small>{po.supplier_name} · {statusLabel(po.kind)}</small></span><StatusPill value={po.status}/><b>{po.items?.length || 0} line(s)</b>
        </div>)}</div>
      </section>
      <section className="panel wide">
        <div className="panel-head"><div><h2>Recent activity</h2><p>Append-only operational audit trail.</p></div><Button size="sm" onClick={() => onNavigate('settings')}>Full settings <ChevronRight size={15}/></Button></div>
        {!data.activity?.length && <EmptyState icon={History} title="No recorded actions" description="Changes you make in the workspace are logged here."/>}
        <div className="compact-list">{data.activity?.map(entry => <div key={entry.id}>
          <span><strong>{statusLabel(entry.action)}</strong><small>{entry.actor} · {entry.entity} · {formatTime(entry.created_at)}</small></span><span className="mono">{entry.entity_id || '—'}</span>
        </div>)}</div>
      </section>
    </div>
  </div>
}

// ---------------------------------------------------------------------------
// Orders
// ---------------------------------------------------------------------------

const ORDER_FILTERS = ['ALL', 'PLACED', 'UNDER_REVIEW', 'CHANGES_PROPOSED', 'ACCEPTED', 'OUT_FOR_DELIVERY', 'DELIVERED', 'REJECTED']

export function Orders({pid, revision, refresh, selectedId, onSelectOrder, onNavigate}) {
  const toast = useToast()
  const [filter, setFilter] = useState('ALL')
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const [form, setForm] = useState(null)
  const [captainLink, setCaptainLink] = useState('')
  const debounced = useDebounced(query, 250)
  const orders = useOps(`/orders?pharmacy_id=${pid}`, [revision])
  const action = useAction(toast, () => { refresh(); setForm(null) })
  const rows = useMemo(() => (orders.data || []).filter(order => {
    if (filter !== 'ALL' && order.status !== filter) return false
    const needle = `${order.order_number} ${order.id} ${order.items.map(item => item.medicine_name).join(' ')}`.toLowerCase()
    return !debounced || needle.includes(debounced.toLowerCase())
  }), [orders.data, filter, debounced])
  const selected = rows.find(order => String(order.id) === String(selectedId)) || rows[0]
  const detail = useOps(selected ? `/orders/${selected.id}` : null, [selected?.id, revision])

  useEffect(() => setPage(1), [filter, debounced])
  useEffect(() => { if (selected && onSelectOrder) onSelectOrder(selected.id) }, [selected?.id])

  function requestAction(config) {
    action.setConfirm({...config, pharmacyId: pid})
  }

  async function dispatch(result) {
    if (!result || result.status !== 'OUT_FOR_DELIVERY') return
    try {
      const link = await apiPost(`/tracking/orders/${result.id}/captain-link`, {pharmacy_id: pid})
      setCaptainLink(`/captain/${link.token}`)
    } catch (err) { toast(errorMessage(err), 'error') }
  }

  function openReview() {
    setForm({kind: 'review', prescription_verified: detail.data?.requires_prescription ? false : true, doctor_verified: false, prescribing_doctor_name: '', doctor_reg_number: ''})
  }
  function openPropose(item) {
    setForm({kind: 'propose', original_medicine_code: item.medicine_code, proposed_medicine_identifier: '', proposed_medicine_name: '', proposed_unit_price_inr: item.unit_price_inr, proposed_quantity: item.quantity, reason: ''})
  }
  function openReject() { setForm({kind: 'reject', reason: ''}) }
  function openAccept() {
    setForm({kind: 'accept', prescription_verified: Boolean(detail.data?.prescription_verified), doctor_verified: Boolean(detail.data?.doctor_verified), prescribing_doctor_name: detail.data?.prescribing_doctor_name || '', doctor_reg_number: detail.data?.doctor_reg_number || ''})
  }

  function submitForm(event) {
    event.preventDefault()
    if (!selected || !form) return
    if (form.kind === 'review') {
      requestAction({title: 'Start pharmacist review?', description: 'This moves the order into review. Confirm only when you have checked the items and prescription.', endpoint: `/orders/${selected.id}/review`,
        body: {pharmacist_name: 'Pharmacist', prescription_verified: form.prescription_verified, prescribing_doctor_name: form.prescribing_doctor_name || null, doctor_reg_number: form.doctor_reg_number || null, doctor_verified: form.doctor_verified},
        details: [`Order: ${selected.order_number}`, `Prescription verified: ${form.prescription_verified ? 'Yes' : 'No'}`], success: 'Review started.'})
    } else if (form.kind === 'propose') {
      requestAction({title: 'Propose a substitute?', description: 'The customer must approve this proposal before you can accept the order.', endpoint: `/orders/${selected.id}/propose-change`,
        body: {original_medicine_code: form.original_medicine_code, proposed_medicine_identifier: form.proposed_medicine_identifier, proposed_medicine_name: form.proposed_medicine_name || null, proposed_unit_price_inr: Number(form.proposed_unit_price_inr), proposed_quantity: Number(form.proposed_quantity), reason: form.reason, pharmacist_name: 'Pharmacist'},
        details: [`Replace: ${form.original_medicine_code}`, `With: ${form.proposed_medicine_identifier}`, `Reason: ${form.reason}`], success: 'Substitution proposed. It is awaiting customer approval.'})
    } else if (form.kind === 'reject') {
      requestAction({title: 'Reject this order?', description: 'The customer will see the recorded reason. This cannot be undone.', danger: true, endpoint: `/orders/${selected.id}/reject`,
        body: {actor_type: 'PHARMACIST', actor_id: 'Pharmacist', reason: form.reason}, details: [`Order: ${selected.order_number}`, `Reason: ${form.reason}`], success: 'Order rejected.'})
    } else if (form.kind === 'accept') {
      requestAction({title: 'Accept this order?', description: 'Confirm that the prescription and item checks are complete.', endpoint: `/orders/${selected.id}/accept`,
        body: {pharmacist_name: 'Pharmacist', prescription_verified: form.prescription_verified, prescribing_doctor_name: form.prescribing_doctor_name || null, doctor_reg_number: form.doctor_reg_number || null, doctor_verified: form.doctor_verified},
        details: [`Order: ${selected.order_number}`, `Total: ${moneyExact.format(detail.data?.total_amount_inr || 0)}`, `Prescription verified: ${form.prescription_verified ? 'Yes' : 'No'}`], success: 'Order accepted and ready for fulfilment.'})
    }
  }

  if (orders.loading) return <><PageHeader page="orders"/><LoadingState/></>
  if (orders.error) return <><PageHeader page="orders"/><ErrorState message={orders.error} onRetry={orders.reload}/></>
  const columns = [
    {key: 'order', label: 'Order', render: row => <span><strong>{row.order_number}</strong><small>{formatTime(row.created_at)} · {row.elder_id}</small></span>},
    {key: 'items', label: 'Items', render: row => `${row.items.length} · ${row.items.map(item => item.medicine_name).slice(0, 2).join(', ')}`},
    {key: 'total', label: 'Total', render: row => money.format(row.total_amount_inr)},
    {key: 'status', label: 'Status', render: row => <StatusPill value={row.status}/>},
    {key: 'rx', label: 'Rx', render: row => row.requires_prescription ? (row.prescription_verified ? 'Verified' : 'Check') : '—'},
  ]
  return <div className="page">
    <PageHeader page="orders" description="Review, propose changes, accept, dispatch and record delivery. Every change asks for confirmation." actions={<Button icon={RefreshCw} onClick={refresh}>Refresh</Button>}/>
    <div className="toolbar">
      <div className="filter-chips">{ORDER_FILTERS.map(status => <button className={filter === status ? 'active' : ''} key={status} onClick={() => setFilter(status)}>{status === 'ALL' ? 'All' : statusLabel(status)}</button>)}</div>
      <label className="search"><Search size={16}/><input aria-label="Search orders" value={query} onChange={event => setQuery(event.target.value)} placeholder="Order number, patient or medicine"/></label>
    </div>
    <div className="split-view">
      <section className="panel table-panel">
        <DataTable columns={columns} rows={rows.slice((page - 1) * 10, page * 10)} rowKey={row => row.id} onRowClick={row => onSelectOrder?.(row.id)} compact
          empty={{title: 'No orders match', description: 'Adjust the filter or check again later.'}}/>
        <Paginator page={page} pageSize={10} total={rows.length} onChange={setPage}/>
      </section>
      <section className="panel detail-panel">
        {!selected ? <EmptyState icon={ClipboardCheck} title="Select an order" description="Choose a ticket to see its items and actions."/> : detail.loading || !detail.data ? <LoadingState/> : detail.error ? <ErrorState message={detail.error} onRetry={detail.reload}/> : <>
          <div className="detail-head"><div><span className="eyebrow">{selected.order_number}</span><h2>{statusLabel(detail.data.status)}</h2></div><StatusPill value={detail.data.status}/></div>
          <dl className="detail-grid">
            <div><dt>Customer ID</dt><dd>{detail.data.elder_id}</dd></div>
            <div><dt>Delivery address</dt><dd>{detail.data.delivery_address || 'Not recorded'}</dd></div>
            <div><dt>Payment</dt><dd>{statusLabel(detail.data.payment_method)}</dd></div>
            <div><dt>Placed</dt><dd>{formatDate(detail.data.created_at)}</dd></div>
          </dl>
          <h3 className="subheading">Items</h3>
          <div className="order-lines">{detail.data.items.map(item => <div className="order-line" key={item.id}>
            <span><strong>{item.medicine_name}</strong><small>{item.schedule} · {item.medicine_code}</small></span><span>× {item.quantity}</span><b>{moneyExact.format(item.line_total_inr)}</b>
          </div>)}</div>
          <div className="order-total"><span>Total payable</span><strong>{moneyExact.format(detail.data.total_amount_inr)}</strong></div>
          {detail.data.has_pending_changes && <div className="inline-warning"><AlertTriangle size={16}/> A substitution is awaiting customer approval.</div>}
          {captainLink && detail.data.status === 'OUT_FOR_DELIVERY' && <div className="inline-note"><Truck size={16}/> Delivery sharing link: <a href={captainLink} target="_blank" rel="noreferrer">{captainLink}</a></div>}
          <div className="detail-actions">
            {detail.data.status === 'PLACED' && <Button variant="primary" onClick={openReview}><ClipboardCheck size={16}/> Start review</Button>}
            {detail.data.status === 'UNDER_REVIEW' && <>
              <Button onClick={() => openPropose(detail.data.items[0])}><Pill size={16}/> Propose change</Button>
              <Button variant="primary" onClick={openAccept}><Check size={16}/> Accept order</Button>
              <Button variant="danger" onClick={openReject}><X size={16}/> Reject</Button>
            </>}
            {detail.data.status === 'ACCEPTED' && <Button variant="primary" onClick={() => requestAction({title: 'Dispatch this order?', description: 'The delivery captain can then share a live location link.', endpoint: `/orders/${detail.data.id}/dispatch`, body: {pharmacist_name: 'Pharmacist'}, details: [`Order: ${selected.order_number}`], success: 'Order dispatched.', onDone: dispatch})}>
              <Truck size={16}/> Dispatch
            </Button>}
            {detail.data.status === 'OUT_FOR_DELIVERY' && <Button variant="primary" onClick={() => requestAction({title: 'Record delivery?', description: 'Confirm that the order was handed over and payment collected on delivery.', endpoint: `/orders/${detail.data.id}/deliver`, body: {pharmacist_name: 'Pharmacist'}, details: [`Order: ${selected.order_number}`, `Total: ${moneyExact.format(detail.data.total_amount_inr)}`], success: 'Delivery recorded.'})}>
              <PackageCheck size={16}/> Mark delivered
            </Button>}
            {['DELIVERED', 'REJECTED'].includes(detail.data.status) && <div className="inline-note"><Check size={16}/> This order is in a terminal state.</div>}
          </div>
          <h3 className="subheading">Audit trail</h3>
          <div className="audit-list">{detail.data.audit_logs?.slice().reverse().map(log => <div key={log.id}><span><strong>{statusLabel(log.action)}</strong><small>{log.actor_type} · {formatTime(log.created_at)}</small></span><span className="mono">{log.from_state || '—'} → {log.to_state || '—'}</span></div>)}</div>
        </>}
      </section>
    </div>
    {action.dialog}
    {form && <Modal open title={form.kind === 'review' ? 'Start pharmacist review' : form.kind === 'propose' ? 'Propose a substitution' : form.kind === 'reject' ? 'Reject order' : 'Accept order'}
      onClose={() => setForm(null)} footer={<><Button onClick={() => setForm(null)}>Cancel</Button><Button variant="primary" onClick={submitForm}>Continue to confirmation</Button></>}>
      <form className="stack-form" onSubmit={submitForm}>
        {(form.kind === 'review' || form.kind === 'accept') && <>
          <label className="check-row"><input type="checkbox" checked={form.prescription_verified} onChange={event => setForm({...form, prescription_verified: event.target.checked})}/> Prescription checked and verified</label>
          <Field label="Prescribing doctor"><input value={form.prescribing_doctor_name} onChange={event => setForm({...form, prescribing_doctor_name: event.target.value})} placeholder="Optional if not required"/></Field>
          <Field label="Doctor registration number"><input value={form.doctor_reg_number} onChange={event => setForm({...form, doctor_reg_number: event.target.value})}/></Field>
          <label className="check-row"><input type="checkbox" checked={form.doctor_verified} onChange={event => setForm({...form, doctor_verified: event.target.checked})}/> Doctor details verified</label>
        </>}
        {form.kind === 'propose' && <>
          <Field label="Replace medicine"><input value={form.original_medicine_code} readOnly/></Field>
          <Field label="Proposed medicine code"><input required value={form.proposed_medicine_identifier} onChange={event => setForm({...form, proposed_medicine_identifier: event.target.value})} placeholder="MED-004"/></Field>
          <Field label="Proposed name (optional)"><input value={form.proposed_medicine_name} onChange={event => setForm({...form, proposed_medicine_name: event.target.value})}/></Field>
          <div className="form-grid"><Field label="Unit price"><input type="number" min="0" step="0.01" value={form.proposed_unit_price_inr} onChange={event => setForm({...form, proposed_unit_price_inr: event.target.value})}/></Field>
            <Field label="Quantity"><input type="number" min="1" max="20" value={form.proposed_quantity} onChange={event => setForm({...form, proposed_quantity: event.target.value})}/></Field></div>
          <Field label="Reason"><textarea rows={3} required minLength={3} value={form.reason} onChange={event => setForm({...form, reason: event.target.value})} placeholder="Why is this substitute appropriate?"/></Field>
        </>}
        {form.kind === 'reject' && <Field label="Reason"><textarea rows={3} required minLength={3} value={form.reason} onChange={event => setForm({...form, reason: event.target.value})} placeholder="Record a clear reason for the customer"/></Field>}
      </form>
    </Modal>}
  </div>
}

// ---------------------------------------------------------------------------
// Prescriptions
// ---------------------------------------------------------------------------

export function Prescriptions({pid, revision, refresh, selectedId, onSelect}) {
  const toast = useToast()
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [edit, setEdit] = useState(null)
  const [confirm, setConfirm] = useState(null)
  const [busy, setBusy] = useState(false)
  const list = useOps(`/ops/pharmacies/${pid}/prescriptions${statusFilter === 'ALL' ? '' : `?status=${statusFilter}`}`, [revision, statusFilter])
  const selected = list.data?.find(item => String(item.id) === String(selectedId)) || list.data?.[0]
  useEffect(() => {
    if (selected) setEdit({patient: selected.extracted?.patient || '', doctor: selected.extracted?.doctor || '', date: selected.extracted?.date || '', medicines: (selected.extracted?.medicines || []).join('\n'), uncertain: [...(selected.uncertain_fields || [])], notes: ''})
  }, [selected?.id, revision])

  async function run() {
    if (!confirm) return
    setBusy(true)
    try {
      await apiPost(`/ops/prescriptions/${confirm.id}/review`, confirm.body, {idempotencyKey: crypto.randomUUID()})
      publishLocal('prescription.reviewed', {message: `${confirm.body.status.toLowerCase().replace('_', ' ')} prescription recorded.`, status: confirm.body.status}, {role: 'PHARMACIST', pharmacy_id: pid, elder_id: selected?.elder_id})
      toast('Prescription decision recorded.')
      setConfirm(null); refresh()
    } catch (err) { toast(errorMessage(err), 'error') }
    finally { setBusy(false) }
  }

  if (list.loading) return <><PageHeader page="prescriptions"/><LoadingState/></>
  if (list.error) return <><PageHeader page="prescriptions"/><ErrorState message={list.error} onRetry={list.reload}/></>
  return <div className="page">
    <SharedImages id={pid} pharmacy/>
    <PageHeader page="prescriptions" description="Inspect extracted fields, mark uncertainty, and record an explicit verification decision." actions={<Button icon={RefreshCw} onClick={refresh}>Refresh</Button>}/>
    <div className="toolbar"><div className="filter-chips">{['ALL', 'PENDING', 'VERIFIED', 'REJECTED', 'NEEDS_CLARIFICATION'].map(status => <button className={statusFilter === status ? 'active' : ''} key={status} onClick={() => setStatusFilter(status)}>{status === 'ALL' ? 'All' : statusLabel(status)}</button>)}</div></div>
    <div className="split-view">
      <section className="panel table-panel"><DataTable compact rowKey={row => row.id} onRowClick={row => onSelect(row.id)}
        columns={[{key: 'ref', label: 'Reference', render: row => <span><strong>{row.reference}</strong><small>{row.document_name}</small></span>},
          {key: 'patient', label: 'Patient', render: row => row.extracted?.patient || '—'},
          {key: 'status', label: 'Status', render: row => <StatusPill value={row.status}/>},
          {key: 'date', label: 'Uploaded', render: row => formatDate(row.created_at)}]}
        rows={list.data || []} empty={{title: 'No prescriptions', description: 'Uploaded documents appear here for review.'}}/>
      </section>
      <section className="panel detail-panel">
        {!selected || !edit ? <EmptyState icon={FileText} title="Select a prescription" description="Extracted fields and uncertainty flags will appear here."/> : <>
          <div className="detail-head"><div><span className="eyebrow">{selected.reference}</span><h2>{selected.document_name}</h2></div><StatusPill value={selected.status}/></div>
          <p className="verification-note"><ShieldAlert size={15}/> Extraction is simulated metadata, not OCR. Confirm against the original document.</p>
          <div className="stack-form">
            <Field label="Patient"><input value={edit.patient} disabled={selected.status !== 'PENDING'} onChange={event => setEdit({...edit, patient: event.target.value})}/></Field>
            <Field label="Doctor"><input value={edit.doctor} disabled={selected.status !== 'PENDING'} onChange={event => setEdit({...edit, doctor: event.target.value})}/></Field>
            <Field label="Date"><input value={edit.date} disabled={selected.status !== 'PENDING'} onChange={event => setEdit({...edit, date: event.target.value})}/></Field>
            <Field label="Medicines (one per line)"><textarea rows={4} disabled={selected.status !== 'PENDING'} value={edit.medicines} onChange={event => setEdit({...edit, medicines: event.target.value})}/></Field>
            <fieldset disabled={selected.status !== 'PENDING'}><legend className="field-label">Unclear fields</legend>
              <div className="check-group">{['patient', 'doctor', 'date', 'medicines'].map(key => <label className="check-row" key={key}>
                <input type="checkbox" checked={edit.uncertain.includes(key)} onChange={event => setEdit({...edit, uncertain: event.target.checked ? [...edit.uncertain, key] : edit.uncertain.filter(item => item !== key)})}/> {statusLabel(key)}
              </label>)}</div>
            </fieldset>
            <Field label="Review notes"><textarea rows={2} value={edit.notes} onChange={event => setEdit({...edit, notes: event.target.value})} placeholder="Optional context for the decision"/></Field>
          </div>
          {selected.status === 'PENDING' ? <div className="detail-actions">
            <Button variant="primary" onClick={() => setConfirm({id: selected.id, body: {status: 'VERIFIED', reviewer: 'Pharmacist', review_notes: edit.notes || null, extracted: {patient: edit.patient, doctor: edit.doctor, date: edit.date, medicines: edit.medicines.split('\n').map(value => value.trim()).filter(Boolean), source: 'PHARMACIST_CONFIRMED'}}, title: 'Verify this prescription?', description: 'Confirm that you checked the fields against the document.', details: [`Reference: ${selected.reference}`, `Patient: ${edit.patient || '—'}`, `Unclear: ${edit.uncertain.join(', ') || 'none'}`], success: 'Prescription verified.'})}>
              <BadgeCheck size={16}/> Verify
            </Button>
            <Button onClick={() => setConfirm({id: selected.id, body: {status: 'NEEDS_CLARIFICATION', reviewer: 'Pharmacist', review_notes: edit.notes || `Unclear: ${edit.uncertain.join(', ')}`, extracted: {patient: edit.patient, doctor: edit.doctor, date: edit.date, medicines: edit.medicines.split('\n').filter(Boolean)}}, title: 'Request clarification?', description: 'The prescription will stay unresolved until details are checked.', details: [`Reference: ${selected.reference}`, `Unclear: ${edit.uncertain.join(', ') || 'not specified'}`], success: 'Clarification requested.'})}>Clarify</Button>
            <Button variant="danger" onClick={() => setConfirm({id: selected.id, body: {status: 'REJECTED', reviewer: 'Pharmacist', review_notes: edit.notes || null}, title: 'Reject this prescription?', description: 'Record why the document cannot be accepted.', details: [`Reference: ${selected.reference}`], success: 'Prescription rejected.', danger: true})}>Reject</Button>
          </div> : <div className="inline-note"><Check size={16}/> Reviewed by {selected.reviewer} · {formatDate(selected.reviewed_at)}</div>}
        </>}
      </section>
    </div>
    <ConfirmDialog open={Boolean(confirm)} title={confirm?.title} description={confirm?.description} details={confirm?.details && <ul className="confirm-list">{confirm.details.map((line, index) => <li key={index}>{line}</li>)}</ul>}
      confirmLabel="Record decision" busy={busy} danger={confirm?.danger} onClose={() => setConfirm(null)} onConfirm={run}/>
  </div>
}

// ---------------------------------------------------------------------------
// Inventory
// ---------------------------------------------------------------------------

export function Inventory({pid, revision, refresh}) {
  const toast = useToast()
  const [code, setCode] = useState('')
  const [expiring, setExpiring] = useState('')
  const [batchForm, setBatchForm] = useState(null)
  const [adjust, setAdjust] = useState(null)
  const [fefo, setFefo] = useState({code: '', quantity: 1})
  const [fefoResult, setFefoResult] = useState(null)
  const debounced = useDebounced(code, 300)
  const params = new URLSearchParams()
  if (debounced) params.set('medicine_code', debounced)
  if (expiring) params.set('expiring_days', expiring)
  const qs = params.toString()
  const batches = useOps(`/ops/pharmacies/${pid}/batches${qs ? `?${qs}` : ''}`, [revision, debounced, expiring])
  const history = useOps(`/ops/pharmacies/${pid}/stock-history${debounced ? `?medicine_code=${encodeURIComponent(debounced)}` : ''}`, [revision, debounced])
  const action = useAction(toast, refresh)

  async function runFefo(event) {
    event.preventDefault()
    try {
      const result = await apiGet(`/ops/pharmacies/${pid}/fefo?code=${encodeURIComponent(fefo.code)}&quantity=${fefo.quantity}`)
      setFefoResult(result)
    } catch (err) { toast(errorMessage(err), 'error') }
  }

  if (batches.loading) return <><PageHeader page="inventory"/><LoadingState/></>
  if (batches.error) return <><PageHeader page="inventory"/><ErrorState message={batches.error} onRetry={batches.reload}/></>
  return <div className="page">
    <PageHeader page="inventory" description="Batches, available and reserved stock, expiries, adjustments and FEFO allocation." actions={<><Button onClick={refresh} icon={RefreshCw}>Refresh</Button><Button variant="primary" icon={Plus} onClick={() => setBatchForm({medicine_code: debounced || '', batch_number: '', manufacturing_date: '', expiry_date: '', available_qty: 0, reserved_qty: 0, unit_cost: 0})}>Add batch</Button></>}/>
    <div className="toolbar">
      <label className="search"><Search size={16}/><input aria-label="Filter by medicine code" value={code} onChange={event => setCode(event.target.value)} placeholder="Medicine code, e.g. MED-001"/></label>
      <Select aria-label="Expiry window" value={expiring} onChange={event => setExpiring(event.target.value)} options={[{value: '', label: 'All batches'}, {value: '30', label: 'Expiring in 30 days'}, {value: '60', label: 'Expiring in 60 days'}, {value: '90', label: 'Expiring in 90 days'}]}/>
    </div>
    <section className="panel table-panel"><DataTable compact columns={[
      {key: 'code', label: 'Medicine', render: row => <span><strong>{row.medicine_code}</strong><small>{row.source.replaceAll('_', ' ').toLowerCase()}</small></span>},
      {key: 'batch', label: 'Batch', render: row => row.batch_number},
      {key: 'expiry', label: 'Expiry', render: row => <span className={new Date(row.expiry_date) < new Date() ? 'danger-text' : ''}>{row.expiry_date}</span>},
      {key: 'available', label: 'Available', render: row => <b className={row.available_qty <= 8 ? 'warn-text' : ''}>{row.available_qty}</b>},
      {key: 'reserved', label: 'Reserved', render: row => row.reserved_qty},
      {key: 'cost', label: 'Unit cost', render: row => money.format(row.unit_cost)},
      {key: 'actions', label: '', render: row => <Button size="sm" onClick={() => setAdjust({id: row.id, code: row.medicine_code, batch: row.batch_number, delta: 1, reason: ''})}>Adjust</Button>},
    ]} rows={batches.data || []} empty={{title: 'No batches found', description: 'Add a batch or clear your filters.'}}/>
    </section>
    <div className="dashboard-grid">
      <section className="panel"><div className="panel-head"><div><h2>FEFO allocation check</h2><p>Earliest expiry first; expired batches are excluded.</p></div></div>
        <form className="form-row" onSubmit={runFefo}><Field label="Medicine code"><input required value={fefo.code} onChange={event => setFefo({...fefo, code: event.target.value})} placeholder="MED-001"/></Field>
          <Field label="Quantity"><input type="number" min="1" value={fefo.quantity} onChange={event => setFefo({...fefo, quantity: event.target.value})}/></Field><Button variant="primary" type="submit">Check allocation</Button></form>
        {fefoResult && <div className="fefo-result"><p><strong>{fefoResult.allocated}</strong> of {fefoResult.requested} packs allocated · shortfall {fefoResult.shortfall}</p>
          <div className="compact-list">{fefoResult.picks.map(pick => <div key={pick.batch_id}><span><strong>{pick.batch_number}</strong><small>{pick.expiry_date}</small></span><b>{pick.quantity}</b></div>)}</div>
          <small>{fefoResult.method}</small></div>}
      </section>
      <section className="panel"><div className="panel-head"><div><h2>Stock movement history</h2><p>Reason-bearing adjustments only.</p></div></div>
        <div className="compact-list">{history.data?.slice(0, 10).map(entry => <div key={entry.id}><span><strong>{entry.medicine_code}</strong><small>{entry.reason} · {entry.actor}</small></span><b className={entry.delta > 0 ? 'good-text' : 'danger-text'}>{entry.delta > 0 ? '+' : ''}{entry.delta}</b></div>)}</div>
        {!history.data?.length && <EmptyState icon={History} title="No adjustments yet" description="Batch entries and adjustments are logged here."/>}
      </section>
    </div>
    {action.dialog}
    {batchForm && <Modal open title="Add a batch" onClose={() => setBatchForm(null)} footer={<><Button onClick={() => setBatchForm(null)}>Cancel</Button><Button variant="primary" onClick={() => action.setConfirm({title: 'Add this batch?', description: 'This increases recorded stock and creates an adjustment entry.', endpoint: `/ops/pharmacies/${pid}/batches`, body: batchForm, details: [`Medicine: ${batchForm.medicine_code}`, `Batch: ${batchForm.batch_number}`, `Expiry: ${batchForm.expiry_date}`, `Available: ${batchForm.available_qty}`], success: 'Batch added.'})}>Continue to confirmation</Button></>}>
      <div className="form-grid"><Field label="Medicine code"><input required value={batchForm.medicine_code} onChange={event => setBatchForm({...batchForm, medicine_code: event.target.value})}/></Field>
        <Field label="Batch number"><input required value={batchForm.batch_number} onChange={event => setBatchForm({...batchForm, batch_number: event.target.value})}/></Field>
        <Field label="Manufacturing date"><input type="date" value={batchForm.manufacturing_date} onChange={event => setBatchForm({...batchForm, manufacturing_date: event.target.value})}/></Field>
        <Field label="Expiry date"><input type="date" required value={batchForm.expiry_date} onChange={event => setBatchForm({...batchForm, expiry_date: event.target.value})}/></Field>
        <Field label="Available packs"><input type="number" min="0" value={batchForm.available_qty} onChange={event => setBatchForm({...batchForm, available_qty: event.target.value})}/></Field>
        <Field label="Reserved packs"><input type="number" min="0" value={batchForm.reserved_qty} onChange={event => setBatchForm({...batchForm, reserved_qty: event.target.value})}/></Field>
        <Field label="Unit cost (INR)"><input type="number" min="0" step="0.01" value={batchForm.unit_cost} onChange={event => setBatchForm({...batchForm, unit_cost: event.target.value})}/></Field>
      </div>
    </Modal>}
    {adjust && <Modal open title="Adjust stock" description={`${adjust.code} · ${adjust.batch}`} onClose={() => setAdjust(null)} footer={<><Button onClick={() => setAdjust(null)}>Cancel</Button><Button variant="primary" onClick={() => action.setConfirm({title: 'Record this adjustment?', description: 'A positive number adds stock; a negative number removes it.', endpoint: `/ops/batches/${adjust.id}/adjust`, body: {delta: Number(adjust.delta), reason: adjust.reason, actor: 'Pharmacist'}, details: [`Batch: ${adjust.batch}`, `Change: ${adjust.delta > 0 ? '+' : ''}${adjust.delta} packs`, `Reason: ${adjust.reason}`], success: 'Stock adjusted.'})}>Continue to confirmation</Button></>}>
      <div className="stack-form"><Field label="Change in packs"><input type="number" required min={-9999} max={9999} value={adjust.delta} onChange={event => setAdjust({...adjust, delta: event.target.value})}/></Field>
        <Field label="Reason"><input required minLength={3} value={adjust.reason} onChange={event => setAdjust({...adjust, reason: event.target.value})} placeholder="e.g. Physical count correction"/></Field></div>
    </Modal>}
  </div>
}

// ---------------------------------------------------------------------------
// Procurement and pre-orders
// ---------------------------------------------------------------------------

const NEXT_STATUS = {
  REQUESTED: ['SUPPLIER_INQUIRY', 'APPROVED', 'CANCELLED'],
  SUPPLIER_INQUIRY: ['AVAILABILITY_CONFIRMED', 'CANCELLED'],
  AVAILABILITY_CONFIRMED: ['AWAITING_CUSTOMER_APPROVAL', 'APPROVED', 'CANCELLED'],
  AWAITING_CUSTOMER_APPROVAL: ['PROCUREMENT_INITIATED', 'CANCELLED'],
  APPROVED: ['INCOMING', 'CANCELLED'],
  INCOMING: ['STOCK_RECEIVED', 'CANCELLED'],
  PROCUREMENT_INITIATED: ['STOCK_RECEIVED', 'CANCELLED'],
  READY_FOR_FULFILMENT: [],
  STOCK_RECEIVED: ['READY_FOR_FULFILMENT'],
  CANCELLED: [],
}

export function PurchasePage({pid, kind, revision, refresh}) {
  const toast = useToast()
  const isPreorder = kind === 'PREORDER'
  const [form, setForm] = useState(null)
  const [receive, setReceive] = useState(null)
  const action = useAction(toast, refresh)
  const suppliers = useOps(`/ops/pharmacies/${pid}/suppliers`, [revision])
  const list = useOps(`/ops/pharmacies/${pid}/purchase-orders?kind=${kind}`, [revision])
  const pageTitle = isPreorder ? 'pre-orders' : 'procurement'

  function newOrder() {
    setForm({kind, supplier_id: suppliers.data?.[0]?.id || '', supplier_name: suppliers.data?.[0]?.name || '', items: [{medicine_code: '', quantity: 1}], expected_date: '', notes: ''})
  }

  function requestStatus(row, status) {
    action.setConfirm({title: `${statusLabel(status)}?`, description: `Move ${row.reference} from ${statusLabel(row.status)} to ${statusLabel(status)}.`,
      endpoint: `/ops/purchase-orders/${row.id}/status`, body: {status, actor: 'Pharmacist', note: 'Changed in pharmacy workspace'},
      details: [`Reference: ${row.reference}`, `From: ${statusLabel(row.status)}`, `To: ${statusLabel(status)}`], success: `${row.reference} updated.`})
  }

  if (list.loading || suppliers.loading) return <><PageHeader page={pageTitle}/><LoadingState/></>
  if (list.error || suppliers.error) return <><PageHeader page={pageTitle}/><ErrorState message={list.error || suppliers.error} onRetry={() => {list.reload();suppliers.reload()}}/></>
  return <div className="page">
    <PageHeader page={pageTitle} description={isPreorder
      ? 'Customer-triggered procurement with explicit customer approval before stock is ordered.'
      : 'Recorded supplier rates, lead times and purchase-order workflow.'}
      actions={<><Button icon={RefreshCw} onClick={refresh}>Refresh</Button><Button variant="primary" icon={Plus} onClick={newOrder}>{isPreorder ? 'New pre-order' : 'New purchase order'}</Button></>}/>
    <section className="panel table-panel"><DataTable compact columns={[
      {key: 'ref', label: 'Reference', render: row => <span><strong>{row.reference}</strong><small>{formatDate(row.created_at)}</small></span>},
      {key: 'supplier', label: 'Supplier', render: row => row.supplier_name},
      {key: 'items', label: 'Items', render: row => row.items?.map(item => `${item.medicine_code} × ${item.quantity}`).join(', ') || '—'},
      {key: 'expected', label: 'Expected', render: row => row.expected_date || '—'},
      {key: 'status', label: 'Status', render: row => <StatusPill value={row.status}/>},
      {key: 'actions', label: 'Actions', render: row => <div className="row-actions">
        {NEXT_STATUS[row.status]?.filter(status => status !== 'STOCK_RECEIVED' || !isPreorder).map(status => <Button size="sm" key={status} onClick={() => requestStatus(row, status)}>{statusLabel(status)}</Button>)}
        {row.status === 'STOCK_RECEIVED' && <Button size="sm" onClick={() => setReceive({id: row.id, reference: row.reference, rows: [{medicine_code: '', batch_number: '', manufacturing_date: '', expiry_date: '', available_qty: 0, unit_cost: 0}]})}>Receive stock</Button>}
      </div>},
    ]} rows={list.data || []} empty={{title: `No ${isPreorder ? 'pre-orders' : 'purchase orders'}`, description: 'Create one to start the recorded workflow.'}}/></section>
    {action.dialog}
    {form && <Modal open title={isPreorder ? 'Create pre-order' : 'Create purchase order'} onClose={() => setForm(null)} footer={<><Button onClick={() => setForm(null)}>Cancel</Button><Button variant="primary" onClick={() => {
      if (!form.items[0]?.medicine_code) return toast('Add a medicine code.', 'error')
      action.setConfirm({title: 'Create this order?', description: 'The order is recorded in REQUESTED state. Nothing is sent to a supplier by this prototype.',
        endpoint: `/ops/pharmacies/${pid}/purchase-orders`, body: {...form, supplier_id: form.supplier_id ? Number(form.supplier_id) : null, expected_date: form.expected_date || null, notes: form.notes || null, items: form.items.map(item => ({medicine_code: item.medicine_code, quantity: Number(item.quantity)}))},
        details: [`Supplier: ${form.supplier_name}`, `Items: ${form.items.map(item => `${item.medicine_code} × ${item.quantity}`).join(', ')}`, `Expected: ${form.expected_date || 'Not set'}`], success: 'Order created.'})
    }}>Continue to confirmation</Button></>}>
      <div className="stack-form">
        <Field label="Supplier"><Select value={form.supplier_id} onChange={event => {
          const supplier = suppliers.data.find(item => String(item.id) === event.target.value)
          setForm({...form, supplier_id: event.target.value, supplier_name: supplier?.name || ''})
        }} options={[{value: '', label: 'Choose supplier'}, ...(suppliers.data || []).map(item => ({value: String(item.id), label: `${item.name} · ${item.lead_days} day lead`}))]}/></Field>
        {form.items.map((item, index) => <div className="form-row" key={index}>
          <Field label="Medicine code"><input required value={item.medicine_code} onChange={event => {
            const items = [...form.items]; items[index] = {...item, medicine_code: event.target.value}; setForm({...form, items})
          }} placeholder="MED-001"/></Field>
          <Field label="Packs"><input type="number" min="1" value={item.quantity} onChange={event => {
            const items = [...form.items]; items[index] = {...item, quantity: event.target.value}; setForm({...form, items})
          }}/></Field>
          {form.items.length > 1 && <Button variant="ghost" onClick={() => setForm({...form, items: form.items.filter((_, i) => i !== index)})}>Remove</Button>}
        </div>)}
        <Button size="sm" onClick={() => setForm({...form, items: [...form.items, {medicine_code: '', quantity: 1}]})}><Plus size={14}/> Add another item</Button>
        <Field label="Expected date"><input type="date" value={form.expected_date} onChange={event => setForm({...form, expected_date: event.target.value})}/></Field>
        <Field label="Notes"><textarea rows={2} value={form.notes} onChange={event => setForm({...form, notes: event.target.value})}/></Field>
        <p className="fine-print">Supplier rates and lead times in this prototype are synthetic and are not verified externally.</p>
      </div>
    </Modal>}
    {receive && <Modal open title={`Receive stock · ${receive.reference}`} description="Each line creates or updates a batch and a stock movement." onClose={() => setReceive(null)} size="lg" footer={<><Button onClick={() => setReceive(null)}>Cancel</Button><Button variant="primary" onClick={() => {
      const valid = receive.rows.every(row => row.medicine_code && row.batch_number && row.expiry_date && Number(row.available_qty) >= 0)
      if (!valid) return toast('Complete every batch row.', 'error')
      action.setConfirm({title: 'Record goods receipt?', description: 'Stock and batch records will be updated immediately after confirmation.', endpoint: `/ops/purchase-orders/${receive.id}/receive`, body: {actor: 'Pharmacist', batches: receive.rows.map(row => ({...row, available_qty: Number(row.available_qty), unit_cost: Number(row.unit_cost)}))}, details: receive.rows.map(row => `${row.medicine_code} · ${row.batch_number} · ${row.available_qty} packs · expiry ${row.expiry_date}`), success: 'Goods received into stock.'})
    }}>Continue to confirmation</Button></>}>
      <div className="stack-form">{receive.rows.map((row, index) => <div className="receive-row" key={index}>
        <Field label="Medicine code"><input value={row.medicine_code} onChange={event => {
          const rows = [...receive.rows]; rows[index] = {...row, medicine_code: event.target.value}; setReceive({...receive, rows})
        }}/></Field>
        <Field label="Batch number"><input value={row.batch_number} onChange={event => {
          const rows = [...receive.rows]; rows[index] = {...row, batch_number: event.target.value}; setReceive({...receive, rows})
        }}/></Field>
        <Field label="Expiry"><input type="date" value={row.expiry_date} onChange={event => {
          const rows = [...receive.rows]; rows[index] = {...row, expiry_date: event.target.value}; setReceive({...receive, rows})
        }}/></Field>
        <Field label="Packs"><input type="number" min="0" value={row.available_qty} onChange={event => {
          const rows = [...receive.rows]; rows[index] = {...row, available_qty: event.target.value}; setReceive({...receive, rows})
        }}/></Field>
        <Field label="Unit cost"><input type="number" min="0" step="0.01" value={row.unit_cost} onChange={event => {
          const rows = [...receive.rows]; rows[index] = {...row, unit_cost: event.target.value}; setReceive({...receive, rows})
        }}/></Field>
        {receive.rows.length > 1 && <Button variant="ghost" onClick={() => setReceive({...receive, rows: receive.rows.filter((_, i) => i !== index)})}>Remove</Button>}
      </div>)}
        <Button size="sm" onClick={() => setReceive({...receive, rows: [...receive.rows, {medicine_code: '', batch_number: '', manufacturing_date: '', expiry_date: '', available_qty: 0, unit_cost: 0}]})}><Plus size={14}/> Add batch line</Button>
      </div>
    </Modal>}
  </div>
}

// ---------------------------------------------------------------------------
// Suppliers
// ---------------------------------------------------------------------------

export function Suppliers({pid, revision, refresh}) {
  const toast = useToast()
  const action = useAction(toast, refresh)
  const [form, setForm] = useState(null)
  const blank = {name: '', contact_person: '', phone: '', email: '', city: 'Nagpur', lead_days: 3, payment_terms: '', notes: ''}
  const list = useOps(`/ops/pharmacies/${pid}/suppliers`, [revision])
  if (list.loading) return <><PageHeader page="suppliers"/><LoadingState/></>
  if (list.error) return <><PageHeader page="suppliers"/><ErrorState message={list.error} onRetry={list.reload}/></>
  return <div className="page">
    <PageHeader page="suppliers" description="Recorded suppliers for this pharmacy. Lead times and terms are synthetic demo values." actions={<><Button icon={RefreshCw} onClick={refresh}>Refresh</Button><Button variant="primary" icon={Plus} onClick={() => setForm(blank)}>Add supplier</Button></>}/>
    <section className="panel table-panel"><DataTable compact columns={[
      {key: 'name', label: 'Supplier', render: row => <span><strong>{row.name}</strong><small>{row.contact_person || 'No contact'}</small></span>},
      {key: 'phone', label: 'Phone', render: row => row.phone || '—'},
      {key: 'city', label: 'City', render: row => row.city || '—'},
      {key: 'lead', label: 'Lead time', render: row => `${row.lead_days} day(s)`},
      {key: 'terms', label: 'Terms', render: row => row.payment_terms || '—'},
      {key: 'actions', label: '', render: row => <Button size="sm" onClick={() => setForm(row)}><Pencil size={14}/> Edit</Button>},
    ]} rows={list.data || []} empty={{title: 'No suppliers recorded', description: 'Add a supplier to create purchase orders.'}}/></section>
    {action.dialog}
    {form && <Modal open title={form.id ? 'Edit supplier' : 'Add supplier'} onClose={() => setForm(null)} footer={<><Button onClick={() => setForm(null)}>Cancel</Button><Button variant="primary" onClick={() => action.setConfirm({
      title: form.id ? 'Save supplier changes?' : 'Add this supplier?', description: 'This record is scoped to your pharmacy.',
      endpoint: form.id ? `/ops/suppliers/${form.id}` : `/ops/pharmacies/${pid}/suppliers`,
      method: form.id ? 'PATCH' : 'POST', body: {name: form.name, contact_person: form.contact_person || null, phone: form.phone || null, email: form.email || null, city: form.city || null, lead_days: Number(form.lead_days), payment_terms: form.payment_terms || null, notes: form.notes || null},
      details: [`Name: ${form.name}`, `Lead time: ${form.lead_days} day(s)`], success: 'Supplier saved.',
      execute: form.id ? () => apiPatch(`/ops/suppliers/${form.id}`, {name: form.name, contact_person: form.contact_person || null, phone: form.phone || null, email: form.email || null, city: form.city || null, lead_days: Number(form.lead_days), payment_terms: form.payment_terms || null, notes: form.notes || null}, {idempotencyKey: crypto.randomUUID()}) : null,
    })}>Continue to confirmation</Button></>}>
      <div className="form-grid">
        <Field label="Supplier name" className="wide"><input required minLength={2} value={form.name} onChange={event => setForm({...form, name: event.target.value})}/></Field>
        <Field label="Contact person"><input value={form.contact_person} onChange={event => setForm({...form, contact_person: event.target.value})}/></Field>
        <Field label="Phone"><input value={form.phone} onChange={event => setForm({...form, phone: event.target.value})}/></Field>
        <Field label="Email"><input type="email" value={form.email} onChange={event => setForm({...form, email: event.target.value})}/></Field>
        <Field label="City"><input value={form.city} onChange={event => setForm({...form, city: event.target.value})}/></Field>
        <Field label="Lead time (days)"><input type="number" min="0" max="365" value={form.lead_days} onChange={event => setForm({...form, lead_days: event.target.value})}/></Field>
        <Field label="Payment terms"><input value={form.payment_terms} onChange={event => setForm({...form, payment_terms: event.target.value})}/></Field>
        <Field label="Notes" className="wide"><textarea rows={2} value={form.notes} onChange={event => setForm({...form, notes: event.target.value})}/></Field>
      </div>
    </Modal>}
  </div>
}

// ---------------------------------------------------------------------------
// Policies
// ---------------------------------------------------------------------------

export function Policies({pid, revision, refresh}) {
  const toast = useToast()
  const action = useAction(toast, refresh)
  const [form, setForm] = useState(null)
  const list = useOps(`/ops/pharmacies/${pid}/policies`, [revision])
  if (list.loading) return <><PageHeader page="policies"/><LoadingState/></>
  if (list.error) return <><PageHeader page="policies"/><ErrorState message={list.error} onRetry={list.reload}/></>
  return <div className="page">
    <PageHeader page="policies" description="Versioned local operating rules. Every seeded entry requires legal review before production use." actions={<Button icon={RefreshCw} onClick={refresh}>Refresh</Button>}/>
    <div className="policy-grid">{list.data?.map(policy => <section className="panel policy-card" key={policy.id}>
      <div className="panel-head"><div><span className="eyebrow">{statusLabel(policy.kind)}</span><h2>{policy.title}</h2></div><span className="version-tag">v{policy.version}</span></div>
      <p>{policy.content}</p>
      <dl className="detail-grid"><div><dt>Updated by</dt><dd>{policy.updated_by}</dd></div><div><dt>Last updated</dt><dd>{formatDate(policy.updated_at)}</dd></div></dl>
      {policy.requires_legal_review && <div className="inline-warning"><ShieldAlert size={15}/> Requires legal review before production use</div>}
      <Button size="sm" onClick={() => setForm(policy)}><Pencil size={14}/> Edit policy</Button>
    </section>)}</div>
    {action.dialog}
    {form && <Modal open title={`Edit ${form.title}`} onClose={() => setForm(null)} footer={<><Button onClick={() => setForm(null)}>Cancel</Button><Button variant="primary" onClick={() => {
      const body = {kind: form.kind, title: form.title, content: form.content, requires_legal_review: form.requires_legal_review, updated_by: 'Pharmacist'}
      action.setConfirm({title: 'Save a new policy version?', description: 'The previous version remains visible in the audit trail.', endpoint: `/ops/pharmacies/${pid}/policies`, body,
        details: [`Policy: ${form.title}`, `Version: v${form.version + 1}`, `Legal review: ${form.requires_legal_review ? 'Required' : 'Marked not required'}`], success: 'Policy version saved.'})
    }}>Continue to confirmation</Button></>}>
      <div className="stack-form"><Field label="Title"><input required value={form.title} onChange={event => setForm({...form, title: event.target.value})}/></Field>
        <Field label="Content"><textarea rows={6} required value={form.content} onChange={event => setForm({...form, content: event.target.value})}/></Field>
        <label className="check-row"><input type="checkbox" checked={form.requires_legal_review} onChange={event => setForm({...form, requires_legal_review: event.target.checked})}/> Requires legal review</label></div>
    </Modal>}
  </div>
}

// ---------------------------------------------------------------------------
// Analytics
// ---------------------------------------------------------------------------

export function Analytics({pid, revision, refresh}) {
  const overview = useOps(`/ops/pharmacies/${pid}/overview`, [revision])
  const orders = useOps(`/orders?pharmacy_id=${pid}`, [revision])
  const customers = useOps(`/ops/pharmacies/${pid}/customers`, [revision])
  if (overview.loading || orders.loading) return <><PageHeader page="analytics"/><LoadingState/></>
  if (overview.error || orders.error) return <><PageHeader page="analytics"/><ErrorState message={overview.error || orders.error} onRetry={() => {overview.reload();orders.reload()}}/></>
  const states = {}
  orders.data?.forEach(order => { states[order.status] = (states[order.status] || 0) + 1 })
  const total = orders.data?.length || 1
  const topMedicines = {}
  orders.data?.forEach(order => order.items.forEach(item => { topMedicines[item.medicine_name] = (topMedicines[item.medicine_name] || 0) + item.quantity }))
  const ranked = Object.entries(topMedicines).sort((a, b) => b[1] - a[1]).slice(0, 8)
  return <div className="page">
    <PageHeader page="analytics" description="Derived from live demo records. No external benchmarks or projected figures." actions={<Button icon={RefreshCw} onClick={refresh}>Refresh</Button>}/>
    <div className="kpi-grid compact"><div className="kpi-card"><span className="kpi-label">Today’s recorded value</span><strong>{money.format(overview.data.kpi.today_revenue_inr)}</strong><small>Demo orders only</small></div>
      <div className="kpi-card"><span className="kpi-label">Seven-day value</span><strong>{money.format(overview.data.sales_by_day.reduce((sum, row) => sum + row.amount_inr, 0))}</strong><small>From order totals</small></div>
      <div className="kpi-card"><span className="kpi-label">Orders recorded</span><strong>{orders.data?.length || 0}</strong><small>All states</small></div>
      <div className="kpi-card"><span className="kpi-label">Known customers</span><strong>{customers.data?.length || 0}</strong><small>With an order here</small></div></div>
    <div className="dashboard-grid">
      <section className="panel"><div className="panel-head"><div><h2>Recorded sales trend</h2><p>Seven-day totals from orders placed at this pharmacy.</p></div></div><Sparkline data={overview.data.sales_by_day}/>
        <div className="bar-list">{overview.data.sales_by_day.map(row => <div key={row.date}><span>{formatDate(row.date)}</span><div className="bar-track"><i style={{width: `${Math.max(2, (row.amount_inr / Math.max(...overview.data.sales_by_day.map(item => item.amount_inr), 1)) * 100)}%`}}/></div><b>{money.format(row.amount_inr)}</b></div>)}</div>
      </section>
      <section className="panel"><div className="panel-head"><div><h2>Order states</h2><p>Current distribution.</p></div></div>
        <div className="bar-list">{Object.entries(states).sort((a, b) => b[1] - a[1]).map(([state, count]) => <div key={state}><span>{statusLabel(state)}</span><div className="bar-track"><i style={{width: `${(count / total) * 100}%`}}/></div><b>{count}</b></div>)}</div>
      </section>
      <section className="panel wide"><div className="panel-head"><div><h2>Most requested medicines</h2><p>Units across recorded order items.</p></div></div>
        <div className="bar-list">{ranked.map(([name, count]) => <div key={name}><span>{name}</span><div className="bar-track"><i style={{width: `${(count / Math.max(...ranked.map(item => item[1]), 1)) * 100}%`}}/></div><b>{count}</b></div>)}</div>
      </section>
      <section className="panel wide"><div className="panel-head"><div><h2>Customers served</h2><p>Demo profiles with an order at this pharmacy.</p></div></div>
        <DataTable compact columns={[{key: 'name', label: 'Name', render: row => <span><strong>{row.name}</strong><small>{row.phone}</small></span>}, {key: 'language', label: 'Language', render: row => row.preferred_language}, {key: 'last', label: 'Last order', render: row => row.last_order_number}, {key: 'status', label: 'Status', render: row => <StatusPill value={row.last_order_status}/>}]}
          rows={customers.data?.slice(0, 10) || []} empty={{title: 'No customers yet', description: 'Customers appear after their first order.'}}/>
      </section>
    </div>
  </div>
}

// ---------------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------------

export function Settings({pid, pharmacy, revision, refresh}) {
  const toast = useToast()
  const action = useAction(toast, refresh)
  const [prefs, setLocalPrefs] = useState(getPrefs())
  const [location, setLocation] = useState({address: pharmacy?.address || '', distance_km: pharmacy?.distance_km || 0})
  const audit = useOps(`/ops/pharmacies/${pid}/audit?limit=100`, [revision])
  useEffect(() => { if (pharmacy) setLocation({address: pharmacy.address || '', distance_km: pharmacy.distance_km || 0}) }, [pharmacy?.id])
  const updatePrefs = patch => { setPrefs(patch); setLocalPrefs(getPrefs()) }
  return <div className="page">
    <PageHeader page="settings" description="Pharmacy profile, local preferences and the operational audit trail." actions={<Button icon={RefreshCw} onClick={refresh}>Refresh</Button>}/>
    <div className="settings-grid">
      <section className="panel"><div className="panel-head"><div><h2>Pharmacy profile</h2><p>Bound to this workspace. Role switching requires signing out.</p></div></div>
        <dl className="detail-grid"><div><dt>Name</dt><dd>{pharmacy?.name || `Pharmacy ${pid}`}</dd></div><div><dt>Licence</dt><dd>{pharmacy?.license_number || '—'}</dd></div>
          <div><dt>Pharmacist</dt><dd>{pharmacy?.pharmacist_name || '—'}</dd></div><div><dt>Phone</dt><dd>{pharmacy?.phone || '—'}</dd></div>
          <div><dt>City</dt><dd>{pharmacy?.city || '—'}</dd></div><div><dt>Verification</dt><dd>{pharmacy?.is_verified ? 'Verified licence' : 'Verification pending'}</dd></div></dl>
        <div className="stack-form"><Field label="Delivery address"><textarea rows={2} value={location.address} onChange={event => setLocation({...location, address: event.target.value})}/></Field>
          <Field label="Reference distance (km)"><input type="number" min="0" step="0.1" value={location.distance_km} onChange={event => setLocation({...location, distance_km: event.target.value})}/></Field>
          <Button onClick={() => action.setConfirm({title: 'Save pharmacy location?', description: 'This updates the demo record used for nearby comparisons.', endpoint: `/workspace/pharmacy/${pid}/location`, body: {address: location.address, distance_km: Number(location.distance_km)}, details: [`Address: ${location.address}`, `Distance: ${location.distance_km} km`], success: 'Pharmacy location saved.'})}>Save location</Button></div>
      </section>
      <section className="panel"><div className="panel-head"><div><h2>Workspace preferences</h2><p>Stored in this browser.</p></div></div>
        <div className="stack-form">
          <Field label="Assistant language"><Select value={prefs.language} onChange={event => updatePrefs({language: event.target.value})} options={[{value: 'en-IN', label: 'English'}, {value: 'hi-IN', label: 'हिंदी'}, {value: 'mr-IN', label: 'मराठी'}]}/></Field>
          <label className="check-row"><input type="checkbox" checked={prefs.reducedMotion} onChange={event => updatePrefs({reducedMotion: event.target.checked})}/> Reduce motion</label>
          <label className="check-row"><input type="checkbox" checked={prefs.highContrast} onChange={event => updatePrefs({highContrast: event.target.checked})}/> High contrast</label>
          <Field label={`Text size · ${Math.round(prefs.textScale * 100)}%`}><input type="range" min="0.9" max="1.35" step="0.05" value={prefs.textScale} onChange={event => updatePrefs({textScale: Number(event.target.value)})}/></Field>
          <label className="check-row"><input type="checkbox" checked={prefs.pharmacySidebarCollapsed} onChange={event => updatePrefs({pharmacySidebarCollapsed: event.target.checked})}/> Start with sidebar collapsed</label>
        </div>
      </section>
      <section className="panel wide"><div className="panel-head"><div><h2>Operational audit trail</h2><p>{audit.data?.length || 0} recent entries from this pharmacy.</p></div></div>
        <DataTable compact columns={[{key: 'action', label: 'Action', render: row => <strong>{statusLabel(row.action)}</strong>}, {key: 'actor', label: 'Actor', render: row => row.actor}, {key: 'entity', label: 'Entity', render: row => `${row.entity} ${row.entity_id || ''}`}, {key: 'when', label: 'When', render: row => formatTime(row.created_at)}]}
          rows={audit.data?.slice(0, 25) || []} empty={{title: 'No audit entries', description: 'Actions you take will appear here.'}}/>
      </section>
    </div>
    {action.dialog}
  </div>
}

export const PAGE_COMPONENTS = {Dashboard, Orders, Prescriptions, Inventory, Suppliers, Policies, Analytics, Settings}
