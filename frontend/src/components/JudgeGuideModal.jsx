import React, {useEffect, useState} from 'react'
import {ArrowRight, Info, Mic, ShieldAlert, Smartphone, X} from 'lucide-react'
import {navigate} from '../router'

const SEEN_KEY = 'sahayak:judge-guide-seen:v1'

export function JudgeGuideModal() {
  const [open, setOpen] = useState(() => {
    try {
      return !sessionStorage.getItem(SEEN_KEY)
    } catch {
      return true
    }
  })
  const [health, setHealth] = useState(null)

  useEffect(() => {
    if (!open) return undefined
    let live = true
    fetch('/api/health')
      .then(r => r.json())
      .then(data => { if (live) setHealth(data) })
      .catch(() => {})
    return () => { live = false }
  }, [open])

  function dismiss(goToLogin = false) {
    try { sessionStorage.setItem(SEEN_KEY, '1') } catch { /* ignore */ }
    setOpen(false)
    if (goToLogin) navigate('/customer/login')
  }

  if (!open) return null

  const isSarvamLive = health?.voice_mode === 'SARVAM_LIVE'

  return (
    <div className="judge-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="judge-guide-title">
      <div className="judge-modal-card">
        <div className="judge-modal-head">
          <div className="judge-modal-title-wrap">
            <span className="judge-modal-badge"><Info size={18}/></span>
            <div>
              <span className="judge-modal-eyebrow">JUDGE &amp; DEMO GUIDE</span>
              <h2 id="judge-guide-title">How to Test the Sahayak Prototype</h2>
            </div>
          </div>
          <button type="button" className="judge-modal-close" aria-label="Close guide" onClick={() => dismiss(false)}>
            <X size={18}/>
          </button>
        </div>

        <div className="judge-modal-body">
          <div className="judge-box judge-box-warn">
            <ShieldAlert size={18}/>
            <div>
              <strong>Prototype &amp; Simulation Notice</strong>
              <p>
                <strong>This web app is an early prototype demonstrating the core idea — there are multiple rough edges, and we are actively building a full React Native mobile application</strong> so elders can order medicines from the nearest pharmacy in a <strong>single voice call</strong> without navigating complex screens.
              </p>
            </div>
          </div>

          <div className="judge-box judge-box-voice">
            <Mic size={18}/>
            <div>
              <strong>
                Voice &amp; AI Mode:{' '}
                {isSarvamLive
                  ? 'Sarvam AI + OpenRouter Live (with Browser Web Speech API fallback)'
                  : 'Browser Web Speech API (SpeechRecognition & SpeechSynthesis) + Built-in Simulation'}
              </strong>
              <p>
                <strong>Without server `.env` API keys for Sarvam AI, voice capture &amp; speech run on the Browser Web Speech API (`SpeechRecognition` / `SpeechSynthesis`) and Built-in State Machine Simulation</strong> rather than live Sarvam AI.
              </p>
            </div>
          </div>

          <div className="judge-steps">
            <strong>Quick Step-by-Step Flow for Judges:</strong>
            <ol>
              <li>
                <strong>Do NOT register a new account.</strong> Click <strong>Sign in</strong> (Customer Workspace).
              </li>
              <li>
                Select <strong>Sushila Kulkarni</strong> (seeded elder patient) and click <strong>Continue</strong>.
              </li>
              <li>
                Tap the <strong>Voice / Mic</strong> button (or type in chat) and speak something — e.g.{' '}
                <strong>“I need Telma 40”</strong>, <strong>“Check my medicine box”</strong>, or{' '}
                <strong>“Compare nearby pharmacy prices”</strong>.
              </li>
              <li>
                Review the prepared draft in the <strong>Review Order</strong> panel and tap{' '}
                <strong>Confirm Order</strong> to complete the full flow.
              </li>
            </ol>
          </div>

          <div className="judge-note-row">
            <Smartphone size={16}/>
            <span>
              <strong>Tip:</strong> On desktop Chrome/Edge, microphone works directly on <code>localhost</code>. On a phone over Wi-Fi HTTP, use text chat or enable Chrome’s insecure-origin flag for mic access.
            </span>
          </div>
        </div>

        <div className="judge-modal-foot">
          <button type="button" className="judge-btn-secondary" onClick={() => dismiss(false)}>
            Close
          </button>
          <button type="button" className="judge-btn-primary" onClick={() => dismiss(true)}>
            Sign in as Sushila Kulkarni <ArrowRight size={16}/>
          </button>
        </div>
      </div>
    </div>
  )
}

