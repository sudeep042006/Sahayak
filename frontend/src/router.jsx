import React, {useCallback, useEffect, useState} from 'react'

const POP = 'sahayak:navigate'

export function currentPath() {
  if (location.hash && location.hash.startsWith('#/')) {
    const path = location.hash.slice(1)
    history.replaceState({}, '', path)
    return path
  }
  return location.pathname || '/'
}

export function navigate(to, {replace = false} = {}) {
  if (replace) history.replaceState({}, '', to)
  else history.pushState({}, '', to)
  // Defer the notification so route guards redirecting from an effect are seen
  // by usePath after its listener has been attached on first mount.
  setTimeout(() => window.dispatchEvent(new PopStateEvent(POP)), 0)
  window.scrollTo({top: 0, behavior: 'instant' in document.documentElement.style ? 'instant' : 'auto'})
}

export function usePath() {
  const [path, setPath] = useState(currentPath)
  useEffect(() => {
    const update = () => setPath(currentPath())
    window.addEventListener('popstate', update)
    window.addEventListener(POP, update)
    return () => {
      window.removeEventListener('popstate', update)
      window.removeEventListener(POP, update)
    }
  }, [])
  return [path, useCallback((to, options) => navigate(to, options), [])]
}

export function Link({to, children, onClick, ...props}) {
  return <a href={to} {...props} onClick={event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
    event.preventDefault()
    onClick?.(event)
    navigate(to)
  }}>{children}</a>
}

export function match(pattern, path) {
  if (pattern === path) return {}
  const patternParts = pattern.split('/').filter(Boolean)
  const pathParts = path.split('/').filter(Boolean)
  if (patternParts.length !== pathParts.length) return null
  const params = {}
  for (let i = 0; i < patternParts.length; i += 1) {
    if (patternParts[i].startsWith(':')) params[patternParts[i].slice(1)] = decodeURIComponent(pathParts[i])
    else if (patternParts[i] !== pathParts[i]) return null
  }
  return params
}
