import {useEffect, useState} from 'react'

const SPOTLIGHT_SELECTOR = [
  '.hero-preview', '.step-card', '.price-grid article', '.family-grid article',
  '.capability-grid article', '.safety-grid article', '.feature-visual',
  '.feature-list article', '.faq-list details', '.auth-card', '.kpi-card',
  '.panel', '.quote-card', '.list-item', '.transcript-line', '.agent-message',
  '.modal', '.menu-panel',
].join(', ')

/** Adds a pointer-following glass highlight to cards and surfaces. */
export function installPointerSpotlight() {
  const onMove = event => {
    const target = event.target instanceof Element ? event.target.closest(SPOTLIGHT_SELECTOR) : null
    if (!target) return
    const rect = target.getBoundingClientRect()
    if (!rect.width || !rect.height) return
    target.style.setProperty('--spot-x', `${((event.clientX - rect.left) / rect.width) * 100}%`)
    target.style.setProperty('--spot-y', `${((event.clientY - rect.top) / rect.height) * 100}%`)
  }
  document.addEventListener('pointermove', onMove, {passive: true})
  return () => document.removeEventListener('pointermove', onMove)
}

/** Tracks which landing section is in view for the sticky navigation. */
export function useActiveSection(ids, initial = ids[0]) {
  const [active, setActive] = useState(initial)
  const key = ids.join('|')
  useEffect(() => {
    const update = () => {
      const marker = Math.min(180, window.innerHeight * .25)
      let current = ids[0]
      ids.forEach(id => {
        const element = document.getElementById(id)
        if (element && element.getBoundingClientRect().top <= marker) current = id
      })
      setActive(current)
    }
    update()
    window.addEventListener('scroll', update, {passive: true})
    window.addEventListener('resize', update)
    return () => {
      window.removeEventListener('scroll', update)
      window.removeEventListener('resize', update)
    }
  }, [key])
  return active
}
