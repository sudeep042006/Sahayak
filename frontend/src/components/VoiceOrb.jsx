import React from 'react'

const LABELS = {
  idle: 'Idle', connecting: 'Connecting', listening: 'Listening', speech: 'Speech detected',
  transcribing: 'Transcribing', understanding: 'Understanding', searching: 'Searching',
  executing: 'Executing action', speaking: 'Sahayak is speaking', interrupted: 'Interrupted',
  muted: 'Muted', paused: 'Paused', disconnected: 'Disconnected', error: 'Error',
}

const ACTIVE = new Set(['listening', 'speech', 'transcribing', 'understanding', 'searching', 'executing', 'speaking'])
const PARTICLES = Array.from({length: 9}, (_, index) => index)

/** Audio-reactive translucent voice orb. Pure CSS/SVG; no external renderer or dependency. */
export function VoiceOrb({phase = 'idle', reducedMotion = false, compact = false, showLabel = false, immersive = false, level = 0, speakerLevel = 0}) {
  const state = String(phase).toLowerCase()
  const busy = ACTIVE.has(state)
  const mic = Math.max(0, Math.min(1, Number(level) || 0))
  const speaker = Math.max(0, Math.min(1, Number(speakerLevel) || 0))
  const energy = 0.18 + Math.max(mic, speaker) * 0.82
  const style = {
    '--mic-level': mic.toFixed(3),
    '--speaker-level': speaker.toFixed(3),
    '--orb-energy': energy.toFixed(3),
    '--orb-scale': (1 + energy * 0.045).toFixed(3),
    '--orb-glow': (0.24 + energy * 0.5).toFixed(3),
    '--wave-opacity': (busy ? 0.55 + energy * 0.45 : 0.28).toFixed(3),
  }
  return <div
    className={`voice-orb orb-${state} ${busy ? 'is-busy' : ''} ${reducedMotion ? 'no-motion' : ''} ${compact ? 'orb-compact' : ''} ${immersive ? 'orb-immersive' : ''}`}
    style={style}
    role="img"
    aria-label={`Voice assistant: ${LABELS[state] || state}`}
  >
    <span className="orb-aura" aria-hidden="true"/>
    <span className="orb-ring orb-ring-outer" aria-hidden="true"/>
    <span className="orb-ring orb-ring-inner" aria-hidden="true"/>
    <span className="orb-core" aria-hidden="true">
      <span className="orb-depth"/>
      <span className="orb-liquid orb-liquid-a"/>
      <span className="orb-liquid orb-liquid-b"/>
      <span className="orb-inner-light"/>
      <svg className="orb-wave" viewBox="0 0 120 44" preserveAspectRatio="none" aria-hidden="true">
        <path d="M2 22 C14 10, 22 34, 34 22 S54 10, 66 22 S86 34, 98 22 S112 16, 118 22"/>
        <path d="M2 27 C16 18, 24 36, 38 27 S58 18, 72 27 S92 36, 106 27"/>
        <path d="M2 17 C18 9, 26 29, 42 17 S62 9, 78 17 S98 29, 118 17"/>
      </svg>
      <span className="orb-particles">
        {PARTICLES.map(item => <i key={item} style={{'--particle-index': item}} />)}
      </span>
      <span className="orb-specular"/>
      <span className="orb-rim"/>
    </span>
    {showLabel && <span className="orb-status" aria-live="polite">{LABELS[state] || state}</span>}
  </div>
}

export const VOICE_STATES = LABELS
