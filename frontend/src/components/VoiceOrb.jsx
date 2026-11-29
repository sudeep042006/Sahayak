import React from 'react'

const LABELS = {
  idle: 'Idle', connecting: 'Connecting', listening: 'Listening', speech: 'Speech detected',
  transcribing: 'Transcribing', understanding: 'Understanding', searching: 'Searching',
  executing: 'Executing action', speaking: 'Speaking', interrupted: 'Interrupted',
  muted: 'Muted', paused: 'Paused', disconnected: 'Disconnected', error: 'Error',
}

export function VoiceOrb({phase = 'idle', reducedMotion = false, compact = false, showLabel = false}) {
  const state = String(phase).toLowerCase()
  const busy = ['listening', 'speech', 'transcribing', 'understanding', 'searching', 'executing'].includes(state)
  return <div className={`voice-orb orb-${state} ${busy ? 'is-busy' : ''} ${reducedMotion ? 'no-motion' : ''} ${compact ? 'orb-compact' : ''}`}
    role="img" aria-label={`Voice assistant: ${LABELS[state] || state}`}>
    <span className="orb-halo" aria-hidden="true"/>
    <span className="orb-sphere" aria-hidden="true">
      <span className="orb-shine"/>
      <svg className="orb-wave" viewBox="0 0 120 44" preserveAspectRatio="none">
        <path d="M2 22 C14 10, 22 34, 34 22 S54 10, 66 22 S86 34, 98 22 S112 16, 118 22"/>
        <path d="M2 27 C16 18, 24 36, 38 27 S58 18, 72 27 S92 36, 106 27"/>
        <path d="M2 17 C18 9, 26 29, 42 17 S62 9, 78 17 S98 29, 118 17"/>
      </svg>
    </span>
    {showLabel && <span className="orb-status" aria-live="polite">{LABELS[state] || state}</span>}
  </div>
}

export const VOICE_STATES = LABELS
