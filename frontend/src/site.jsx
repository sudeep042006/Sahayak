import React, {useEffect, useRef, useState} from 'react'
import {AudioLines, ArrowRight, BadgeCheck, CalendarClock, ChevronDown, Clock3, HeartHandshake, Languages, LockKeyhole, MapPin, MessageCircle, Mic2, Pill, ShieldCheck, Store, UsersRound, Wallet} from 'lucide-react'
import {apiGet, money} from './api'
import {Brand, Button, DemoTag, LanguageSelect, usePopover} from './components/ui'
import {useActiveSection} from './effects'
import {getPrefs, setPrefs} from './session'
import {LANGUAGES} from './i18n'
import {Link} from './router'
import {VoiceOrb} from './components/VoiceOrb'

const STEPS = [
  ['Speak naturally', 'Ask for a medicine, your usual medicines, prices nearby or an order update — in English, Hindi or Marathi.'],
  ['See the details', 'Sahayak shows the medicine, nearby pharmacy quotes and the total you will pay before anything is placed.'],
  ['Confirm clearly', 'A named person reviews the order and explicitly confirms. Voice alone never places an order.'],
  ['Track to your door', 'Follow each state from pharmacist review to delivery, with the pharmacy contact available throughout.'],
]

const CAPABILITIES = [
  ['Orders & dispensing', 'Review, accept, reject with a reason, propose alternatives and record delivery states.'],
  ['Prescription desk', 'Inspect documents, record unverified extracted fields, and verify or reject explicitly.'],
  ['Inventory & batches', 'Track available and reserved stock, batch expiries, FEFO picks and reason-bearing adjustments.'],
  ['Procurement', 'Compare recorded supplier rates and lead times, raise purchase orders and receive stock into batches.'],
  ['Policies & audit', 'Version local policies, flag rules requiring legal review and keep an action trail.'],
]

const FAQ = [
  ['Can I place an order with my voice alone?', 'No. Sahayak prepares a draft and reads it back. A person must review the specific items and total, then explicitly confirm on screen.'],
  ['Which languages can I use?', 'The customer assistant supports English, Hindi, Marathi and mixed-language speech. Other Indian languages are available when the optional server translation key is configured.'],
  ['How are nearby prices shown?', 'Prices, distances, stock and delivery details in this prototype are seeded synthetic records for three to four Nagpur demo pharmacies. They are labelled wherever displayed.'],
  ['Does Sahayak diagnose illnesses?', 'No. It helps with medicine information, records and pharmacy coordination. For urgent symptoms, contact local emergency services or a qualified clinician.'],
  ['Are payments taken in the app?', 'No. Payment is recorded as cash or UPI on delivery only; the prototype never charges a card or initiates a transfer.'],
  ['What happens to my prescriptions?', 'Uploaded documents stay in your browser for preview. The pharmacy stores metadata and verification decisions, never raw file contents.'],
]

function Preview() {
  const [phase, setPhase] = useState('idle')
  const [medicine, setMedicine] = useState(null)
  const [quotes, setQuotes] = useState([])
  const [error, setError] = useState('')
  const [step, setStep] = useState(0)
  const timers = useRef([])
  const clear = () => { timers.current.forEach(clearTimeout); timers.current = [] }
  useEffect(() => () => clear(), [])
  async function play() {
    clear()
    setError('')
    setStep(0)
    setPhase('connecting')
    try {
      const [meds, comparison] = await Promise.all([
        apiGet('/catalog/medicines?q=Telma&include_blocked=false'),
        apiGet('/catalog/compare?codes=MED-001'),
      ])
      setMedicine(meds[0] || null)
      setQuotes(comparison.quotes || [])
      timers.current.push(setTimeout(() => {setStep(1);setPhase('listening')}, 500))
      timers.current.push(setTimeout(() => {setStep(2);setPhase('searching')}, 1800))
      timers.current.push(setTimeout(() => {setStep(3);setPhase('speaking')}, 3200))
      timers.current.push(setTimeout(() => setPhase('idle'), 7200))
    } catch (err) {
      setError(err.message)
      setPhase('idle')
    }
  }
  const lines = [
    {role: 'customer', text: 'Telma 40 कुठे मिळेल?', en: 'Where can I get Telma 40 nearby?'},
    {role: 'agent', text: 'I found Telma 40 at nearby pharmacies. Here are the recorded prices.'},
    {role: 'agent', text: quotes.length ? `${quotes.length} pharmacies compared. Lowest medicine price at ${quotes[0]?.pharmacy_name}.` : 'No nearby quotes were available.'},
  ]
  return <div className="hero-preview">
    <div className="preview-top"><span className="preview-dots"><i/><i/><i/></span><span>Sahayak · customer workspace</span><span className="preview-live"><i/> live preview</span></div>
    <div className="preview-body">
      <aside className="preview-side">
        <strong><AudioLines size={15}/> Conversations</strong>
        <span className="preview-new"><Pill size={14}/> New conversation</span>
        <small>Today</small>
        <span className="selected">Telma 40 near me</span>
        <span>Morning medicines</span>
        <small>Yesterday</small>
        <span>Order status</span>
      </aside>
      <div className="preview-main">
        <div className="preview-stage"><VoiceOrb phase={phase} reducedMotion={getPrefs().reducedMotion} compact/></div>
        <div className="preview-transcript" aria-live="polite">
          {step === 0 && <p className="preview-hint">Press play to see a voice request move through search and read-back.</p>}
          {lines.slice(0, step).map((line, index) => <div key={index} className={`preview-line ${line.role}`}>
            <strong>{line.role === 'customer' ? 'You' : 'Sahayak'}</strong><p>{line.text}</p>{line.en && <small>{line.en}</small>}
          </div>)}
        </div>
      </div>
      <aside className="preview-context">
        {medicine ? <>
          <div className="preview-context-head"><Pill size={15}/><strong>{medicine.name}</strong></div>
          <small>{medicine.generic_name} · {medicine.schedule}</small>
          <dl><div><dt>Strength</dt><dd>{medicine.category || 'As labelled'}</dd></div><div><dt>Pack</dt><dd>{medicine.unit_label}</dd></div><div><dt>Rx</dt><dd>{medicine.requires_prescription ? 'Required' : 'Not required'}</dd></div></dl>
          <div className="preview-context-title">Nearby pharmacies <DemoTag label="Demo"/></div>
          {quotes.slice(0, 3).map(quote => <div className="preview-quote" key={quote.pharmacy_id}>
            <span><strong>{quote.pharmacy_name}</strong><small>{quote.distance_km} km · {quote.items[0]?.line_total_inr ? money.format(quote.items[0].line_total_inr) : '—'}</small></span>
            <b>{money.format(quote.total_inr)}</b>
          </div>)}
        </> : <div className="preview-context-empty">{error || 'Medicine details and nearby quotes appear here as the assistant works.'}</div>}
      </aside>
    </div>
    <div className="preview-foot"><Button variant="dark" size="sm" onClick={play}>{step ? 'Replay sample' : 'Play a sample voice request'} <ArrowRight size={15}/></Button><span className="preview-note">Illustrative preview using seeded demo records</span></div>
  </div>
}

function Section({id, eyebrow, title, description, children}) {
  return <section id={id} className="site-section">
    <div className="section-intro"><span className="eyebrow">{eyebrow}</span><h2>{title}</h2>{description && <p>{description}</p>}</div>
    {children}
  </section>
}

export function Site() {
  const [prefs, setLocalPrefs] = useState(getPrefs())
  const nav = usePopover()
  const activeSection = useActiveSection(['home', 'how-it-works', 'voice', 'discovery', 'pricing', 'records', 'family', 'pharmacies', 'about', 'faq'], 'home')
  const scrollTo = id => document.getElementById(id)?.scrollIntoView({behavior: prefs.reducedMotion ? 'auto' : 'smooth'})
  const language = prefs.language
  return <div className="public-site">
    <header className="public-nav">
      <Brand/>
      <nav aria-label="Main navigation">
        {[['home', 'Home'], ['how-it-works', 'How it works'], ['pharmacies', 'For pharmacies'], ['about', 'About']].map(([id, label]) =>
          <button key={id} className={activeSection === id ? 'active' : ''} aria-current={activeSection === id ? 'page' : undefined} onClick={() => scrollTo(id)}>{label}</button>)}
      </nav>
      <div className="nav-right">
        <div className="popover-wrap" ref={nav.ref}>
          <button className="nav-language" onClick={() => nav.setOpen(value => !value)} aria-expanded={nav.open} aria-label="Language"><Languages size={16}/>{LANGUAGES.find(l => l.code === language)?.short}<ChevronDown size={12}/></button>
          {nav.open && <div className="menu-panel language-menu">
            {LANGUAGES.map(item => <button key={item.code} className={item.code === language ? 'selected' : ''} onClick={() => {setPrefs({language: item.code});setLocalPrefs(getPrefs());nav.setOpen(false)}}>{item.label}</button>)}
          </div>}
        </div>
        <Link to="/customer/login" className="nav-signin">Sign in</Link>
        <Link to="/customer/register" className="btn btn-dark btn-sm">Get started <ArrowRight size={15}/></Link>
      </div>
    </header>

    <main>
      <section id="home" className="hero">
        <div className="hero-glow" aria-hidden="true"/>
        <div className="hero-copy">
          <span className="hero-eyebrow"><span/> Voice-first healthcare & pharmacy platform</span>
          <h1>Healthcare, as simple as a conversation.</h1>
          <p>Speak naturally in your language. Find medicines, compare nearby pharmacy prices, manage prescriptions and stay connected with your family.</p>
          <div className="hero-actions">
            <Link to="/customer/register" className="btn btn-primary btn-lg">Start with Sahayak <ArrowRight size={18}/></Link>
            <Link to="/pharmacy/login" className="btn btn-secondary btn-lg"><Store size={18}/> For pharmacies</Link>
          </div>
          <div className="hero-note"><ShieldCheck size={15}/> Prototype demo · synthetic records only · no real payments or diagnoses</div>
        </div>
        <Preview/>
      </section>

      <Section id="how-it-works" eyebrow="HOW IT WORKS" title="A calm path from question to delivery" description="Every step is visible, reversible where appropriate, and confirmed by a person.">
        <div className="step-grid">{STEPS.map(([title, body], index) => <article className="step-card" key={title}>
          <span className="step-number">0{index + 1}</span><h3>{title}</h3><p>{body}</p>
        </article>)}</div>
      </Section>

      <Section id="voice" eyebrow="VOICE-FIRST ASSISTANCE" title="Ask in the words you already use" description="Continuous speech, live read-back and clear next steps. No menus to memorise, no repeated button pressing.">
        <div className="feature-split">
          <div className="feature-visual voice-visual">
            <VoiceOrb phase="listening" reducedMotion={prefs.reducedMotion} compact/>
            <div className="visual-lines"><span className="user-line">“माझ्या नेहमीच्या गोळ्या कित्या आहेत?”</span><span className="agent-line">“You have four Telma 40 tablets recorded. Last updated yesterday.”</span></div>
          </div>
          <div className="feature-list">
            {[['Mixed-language understanding', 'English, Hindi and Marathi — including code-mixed phrases.'], ['Barge-in and interruption', 'Speak over a reply to stop it and be heard immediately.'], ['Accessible by default', 'Large controls, text scaling, reduced motion and screen-reader labels.'], ['Nothing placed by voice alone', 'Orders require a visible, explicit confirmation.']].map(([title, body]) => <article key={title}><Mic2 size={18}/><div><h3>{title}</h3><p>{body}</p></div></article>)}
          </div>
        </div>
      </Section>

      <Section id="discovery" eyebrow="NEARBY DISCOVERY" title="The pharmacies around you, in one view" description="Distance, recorded stock, pack size, delivery availability and verification information stay together.">
        <div className="feature-split reverse">
          <div className="feature-list">
            {[['Local and familiar', 'See the licensed pharmacies serving your area.'], ['Stock without overpromising', 'Only recorded available quantities are shown; reserved stock is separate.'], ['Delivery clarity', 'Fees, estimated arrival and verification time are shown before you choose.']].map(([title, body]) => <article key={title}><MapPin size={18}/><div><h3>{title}</h3><p>{body}</p></div></article>)}
          </div>
          <div className="feature-visual list-visual">
            <div className="visual-head"><Store size={17}/> Nearby pharmacies <DemoTag/></div>
            {[['Shree Gajanan Medical', '1.2 km', 'In stock', '₹232'], ['MedPlus Jamtha', '2.4 km', 'In stock', '₹198'], ['Wellness Forever', '3.1 km', 'Limited', '₹238']].map(row => <div className="visual-row" key={row[0]}><strong>{row[0]}</strong><span>{row[1]}</span><span>{row[2]}</span><b>{row[3]}</b></div>)}
          </div>
        </div>
      </Section>

      <Section id="pricing" eyebrow="TRANSPARENT PRICING" title="Compare the medicine price and the amount you actually pay" description="A cheaper strip is not always the lowest total. Sahayak separates the two and shows delivery costs explicitly.">
        <div className="price-grid">
          <article><Pill size={20}/><h3>Medicine price</h3><p>The recorded price of the exact pack, with strength, manufacturer and schedule.</p></article>
          <article><Wallet size={20}/><h3>Total payable</h3><p>Medicine price plus delivery fee, with taxes and discounts shown on the invoice.</p></article>
          <article><BadgeCheck size={20}/><h3>Verified record</h3><p>Last-updated timestamps and pharmacist verification status on every quote.</p></article>
        </div>
      </Section>

      <Section id="records" eyebrow="MEDICINE & PRESCRIPTION MANAGEMENT" title="Your health records, kept in plain language" description="Recorded quantities, reminders and prescriptions live together — with uncertainty clearly marked.">
        <div className="feature-split">
          <div className="feature-visual record-visual">
            <div className="visual-head"><Pill size={17}/> Your medicines</div>
            {[['Telma 40', '4 tablets recorded', 'Refill suggested'], ['Glycomet-GP 2', '2 tablets recorded', 'Refill soon'], ['Shelcal 500', '12 tablets recorded', 'Updated today']].map(row => <div className="record-row" key={row[0]}><strong>{row[0]}</strong><span>{row[1]}</span><em>{row[2]}</em></div>)}
          </div>
          <div className="feature-list">
            {[['Recorded quantities only', 'Sahayak never claims unrecorded physical stock.'], ['Reminders with history', 'Create recurring reminders, mark taken or skipped, and see the local timezone.'], ['Prescription review', 'Extracted fields are marked pending verification until a pharmacist checks them.'], ['Share with care', 'Send a saved prescription to your pharmacy for review.']].map(([title, body]) => <article key={title}><CalendarClock size={18}/><div><h3>{title}</h3><p>{body}</p></div></article>)}
          </div>
        </div>
      </Section>

      <Section id="family" eyebrow="FAMILY CONNECTIVITY" title="Helpful visibility, with consent" description="Family members can follow order progress and approve pharmacist-proposed changes only where consent has been recorded.">
        <div className="family-grid">
          <article><UsersRound size={20}/><h3>Consent-linked access</h3><p>Only explicitly linked caregivers can view or approve changes.</p></article>
          <article><MessageCircle size={20}/><h3>Shared context</h3><p>Order status, prescription holds and substitution requests stay understandable to everyone involved.</p></article>
          <article><ShieldCheck size={20}/><h3>Revocable by design</h3><p>A caregiver’s permission can be withdrawn; production access requires formal authorisation.</p></article>
        </div>
      </Section>

      <Section id="pharmacies" eyebrow="FOR PHARMACIES" title="An operations desk, not another chat window" description="A dense workstation for orders, prescriptions, inventory, procurement and compliance — with an assistant that asks before changing anything.">
        <div className="capability-grid">{CAPABILITIES.map(([title, body]) => <article key={title}><Store size={18}/><h3>{title}</h3><p>{body}</p></article>)}</div>
        <div className="section-cta"><Link to="/pharmacy/register" className="btn btn-dark">Open a pharmacy workspace <ArrowRight size={16}/></Link><span>Separate sign-in · no customer workspace access</span></div>
      </Section>

      <Section id="about" eyebrow="PRIVACY & SAFETY" title="Built for trust, not for guesswork" description="This is a prototype with simulated authentication. It is intended for fictional records and a trusted environment.">
        <div className="safety-grid">
          <article><LockKeyhole size={20}/><h3>No hidden actions</h3><p>Mutating assistant actions require an explicit confirmation dialog.</p></article>
          <article><ShieldCheck size={20}/><h3>Untrusted input stays inert</h3><p>Uploaded documents and external text are never rendered as HTML or executed.</p></article>
          <article><Clock3 size={20}/><h3>Everything has provenance</h3><p>Timestamps, audit trails and “pending verification” labels are shown where they matter.</p></article>
          <article><HeartHandshake size={20}/><h3>Safety guidance, not diagnosis</h3><p>Urgent-care messages never offer a diagnosis or medication advice.</p></article>
        </div>
      </Section>

      <Section id="faq" eyebrow="FAQ" title="Common questions">
        <div className="faq-list">{FAQ.map(([question, answer]) => <details key={question}><summary>{question}<ChevronDown size={17}/></summary><p>{answer}</p></details>)}</div>
      </Section>
    </main>

    <footer className="site-footer">
      <div><Brand/><p>A voice-first healthcare and pharmacy prototype. Fictional records only.</p></div>
      <div className="footer-links"><Link to="/customer/login">Customer sign in</Link><Link to="/pharmacy/login">Pharmacy sign in</Link><button onClick={() => scrollTo('faq')}>FAQ</button></div>
      <small>© {new Date().getFullYear()} Sahayak · Prototype demo · Not a medical service</small>
    </footer>
  </div>
}
