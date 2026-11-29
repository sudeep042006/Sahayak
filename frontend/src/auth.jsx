import React, {useEffect, useState} from 'react'
import {ArrowRight, AudioLines, Check, Languages, MapPin, ShieldAlert, Store, UserRound} from 'lucide-react'
import {apiGet, apiPost, errorMessage} from './api'
import {Brand, Button, Field, Select} from './components/ui'
import {LANGUAGES} from './i18n'
import {navigate, Link} from './router'
import {ROLE, startSession} from './session'

const ROLE_HOME = {CUSTOMER: '/customer/app', PHARMACIST: '/pharmacy/dashboard'}

function DemoNotice() {
  return <div className="demo-notice"><ShieldAlert size={18}/>
    <div><strong>Prototype demo — synthetic data only</strong><p>Sign-in is simulated in this browser. Use fictional details; no real accounts, prescriptions or payments are handled.</p></div>
  </div>
}

function AuthShell({role, mode, children}) {
  const otherRole = role === ROLE.CUSTOMER ? 'pharmacy' : 'customer'
  const switchMode = mode === 'login' ? 'register' : 'login'
  return <div className="auth-page">
    <aside className="auth-aside">
      <Brand/>
      <div className="auth-aside-copy">
        <span className="eyebrow">{role === ROLE.CUSTOMER ? 'CUSTOMER WORKSPACE' : 'PHARMACY WORKSPACE'}</span>
        <h1>{role === ROLE.CUSTOMER ? 'Care that listens.' : 'The desk that keeps everything in order.'}</h1>
        <p>{role === ROLE.CUSTOMER
          ? 'Speak in your own words about medicines, nearby prices, prescriptions and deliveries. Every important action is shown before it happens.'
          : 'Manage orders, prescriptions, batches and procurement in one focused workspace. The assistant asks before changing records.'}</p>
        <div className="auth-aside-points">
          {(role === ROLE.CUSTOMER
            ? [['Continuous voice, no text box', <AudioLines size={17}/>], ['English · Hindi · Marathi', <Languages size={17}/>], ['Explicit order confirmation', <Check size={17}/>]]
            : [['Orders & dispensing', <Check size={17}/>], ['Inventory & batches', <Check size={17}/>], ['Versioned policies & audit', <Check size={17}/>]])
            .map(([label, icon]) => <span key={label}>{icon}{label}</span>)}
        </div>
      </div>
      <small>Sahayak prototype · fictional records only</small>
    </aside>
    <main className="auth-main">
      <div className="auth-card">
        <span className="eyebrow">{mode === 'login' ? 'WELCOME BACK' : 'CREATE AN ACCOUNT'}</span>
        <h2>{mode === 'login' ? (role === ROLE.CUSTOMER ? 'Sign in to your care space' : 'Sign in to your pharmacy') : (role === ROLE.CUSTOMER ? 'Create your customer profile' : 'Register your pharmacy')}</h2>
        <p className="auth-subtitle">{mode === 'login' ? 'Choose a seeded demo profile to continue.' : 'This prototype stores the profile locally and in the demo database.'}</p>
        <DemoNotice/>
        {children}
        <div className="auth-switch">
          {mode === 'login' ? <>New here? <Link to={`/${otherRole}/${switchMode}`}>Create a profile</Link></> : <>Already have a demo profile? <Link to={`/${role.toLowerCase()}/login`}>Sign in</Link></>}
          <span>·</span>
          <Link to={`/${otherRole}/${mode}`}>{role === ROLE.CUSTOMER ? 'For pharmacies' : 'For customers'}</Link>
        </div>
      </div>
    </main>
  </div>
}

function Login({role}) {
  const [profiles, setProfiles] = useState([])
  const [selected, setSelected] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    let live = true
    apiGet(role === ROLE.CUSTOMER ? '/users/elders' : '/users/pharmacies')
      .then(rows => { if (live) {setProfiles(rows); setSelected(String(rows[0]?.id || ''))} })
      .catch(err => { if (live) setError(errorMessage(err)) })
    return () => { live = false }
  }, [role])
  const profile = profiles.find(item => String(item.id) === selected)
  function submit(event) {
    event.preventDefault()
    if (!profile) {setError('Choose a demo profile to continue.'); return}
    setBusy(true)
    try {
      startSession({
        userId: profile.id,
        role,
        pharmacyId: role === ROLE.PHARMACIST ? profile.id : null,
        name: profile.name,
        language: role === ROLE.CUSTOMER ? profile.preferred_language : 'en-IN',
      })
      navigate(ROLE_HOME[role], {replace: true})
    } catch (err) { setError(errorMessage(err)) }
    finally { setBusy(false) }
  }
  return <AuthShell role={role} mode="login">
    <form className="auth-form" onSubmit={submit}>
      <Field label={role === ROLE.CUSTOMER ? 'Demo customer profile' : 'Registered pharmacy'}>
        <Select value={selected} onChange={event => setSelected(event.target.value)}
          options={profiles.map(item => ({value: String(item.id), label: role === ROLE.CUSTOMER ? `${item.name} · ${item.city} · ${item.age} years` : `${item.name} · ${item.city} · ${item.license_number}`}))}/>
      </Field>
      {profile && <div className="profile-summary">
        {role === ROLE.CUSTOMER ? <UserRound size={18}/> : <Store size={18}/>}
        <span><strong>{profile.name}</strong><small>{role === ROLE.CUSTOMER ? `${profile.address} · ${profile.phone}` : `${profile.pharmacist_name} · ${profile.address}`}</small></span>
      </div>}
      {error && <p className="error" role="alert">{error}</p>}
      <Button variant={role === ROLE.CUSTOMER ? 'primary' : 'dark'} size="lg" type="submit" disabled={busy || !profile}>
        Continue <ArrowRight size={17}/>
      </Button>
    </form>
  </AuthShell>
}

function Register({role}) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event) {
    event.preventDefault()
    const form = event.currentTarget
    const fields = Object.fromEntries(new FormData(form))
    setBusy(true); setError('')
    try {
      const payload = role === ROLE.CUSTOMER
        ? {role: 'USER', name: fields.fullName, phone: fields.phone, age: Number(fields.age),
            preferred_language: fields.language, city: fields.address || 'Nagpur', extra: {address: fields.address, emergencyContact: fields.emergencyContact || ''}}
        : {role: 'PHARMACY', name: fields.pharmacyName, pharmacist_name: fields.pharmacistName,
            phone: fields.contact, license_number: fields.license, city: fields.address || 'Nagpur',
            extra: {email: fields.email, coordinates: fields.coordinates, hours: fields.hours, delivery: fields.delivery, registration: fields.registration}}
      const result = await apiPost('/users/register', payload)
      const userId = result.elder_id || result.pharmacy_id || result.pharmacy?.id
      if (!userId) throw new Error('The demo profile could not be created.')
      startSession({
        userId,
        role,
        pharmacyId: role === ROLE.PHARMACIST ? userId : null,
        name: role === ROLE.CUSTOMER ? fields.fullName : fields.pharmacyName,
        language: role === ROLE.CUSTOMER ? fields.language : 'en-IN',
      })
      form.reset()
      navigate(ROLE_HOME[role], {replace: true})
    } catch (err) { setError(errorMessage(err)) }
    finally { setBusy(false) }
  }
  return <AuthShell role={role} mode="register">
    <form className="auth-form" onSubmit={submit}>
      <div className="form-grid">
        {role === ROLE.CUSTOMER ? <>
          <Field label="Full name"><input name="fullName" required minLength={2} placeholder="e.g. Sushila Kulkarni" autoComplete="name"/></Field>
          <Field label="Phone number"><input name="phone" required minLength={6} placeholder="+91-98230-44112" autoComplete="tel"/></Field>
          <Field label="Age"><input name="age" type="number" min={18} max={120} defaultValue={68} required/></Field>
          <Field label="Preferred language"><Select name="language" options={LANGUAGES.map(l => ({value: l.code, label: l.label}))} defaultValue="mr-IN"/></Field>
          <Field label="Address" className="wide"><input name="address" required minLength={4} placeholder="Flat, street, city" autoComplete="street-address"/></Field>
          <Field label="Emergency contact (optional)" className="wide"><input name="emergencyContact" placeholder="Name and phone number"/></Field>
        </> : <>
          <Field label="Pharmacy name" className="wide"><input name="pharmacyName" required minLength={2} placeholder="Registered pharmacy name"/></Field>
          <Field label="Pharmacist name"><input name="pharmacistName" required minLength={2} placeholder="Full name"/></Field>
          <Field label="Contact number"><input name="contact" required minLength={6} placeholder="+91-98000-00000"/></Field>
          <Field label="Email"><input name="email" type="email" placeholder="pharmacy@example.invalid"/></Field>
          <Field label="Address" className="wide"><input name="address" required minLength={4} placeholder="Street, area, city"/></Field>
          <Field label="Location coordinates (optional)"><input name="coordinates" placeholder="21.1458, 79.0882"/></Field>
          <Field label="Drug licence number"><input name="license" required minLength={4} placeholder="MH-NGP-20-XXXXXX"/></Field>
          <Field label="Pharmacist registration number"><input name="registration" placeholder="Registration number"/></Field>
          <Field label="Operating hours"><input name="hours" defaultValue="09:00 – 21:00"/></Field>
          <Field label="Delivery availability"><Select name="delivery" options={[{value: 'yes', label: 'Local delivery available'}, {value: 'no', label: 'Pickup only'}]}/></Field>
        </>}
      </div>
      {role === ROLE.PHARMACIST && <p className="field-hint"><MapPin size={13}/> Your account is bound to this pharmacy. To change role, sign out first.</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <Button variant={role === ROLE.CUSTOMER ? 'primary' : 'dark'} size="lg" type="submit" disabled={busy}>
        {busy ? 'Creating demo profile…' : 'Create profile'} <ArrowRight size={17}/>
      </Button>
    </form>
  </AuthShell>
}

export function Access({role, mode}) {
  return role === ROLE.CUSTOMER
    ? (mode === 'login' ? <Login role={role}/> : <Register role={role}/>)
    : (mode === 'login' ? <Login role={role}/> : <Register role={role}/>)
}
