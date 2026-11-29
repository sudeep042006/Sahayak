import {useEffect, useRef, useState} from 'react'

const CHANNEL = 'sahayak-events'

export function publishLocal(type, payload = {}, scopes = {}) {
  const event = {type, payload, scopes, at: new Date().toISOString(), local: true}
  try {
    const channel = new BroadcastChannel(CHANNEL)
    channel.postMessage(event)
    channel.close()
  } catch { /* BroadcastChannel unsupported */ }
  window.dispatchEvent(new CustomEvent('sahayak:event', {detail: event}))
  return event
}

/** Scoped WebSocket subscription with backoff reconnect and local event fallback. */
export function useRealtime({role, pharmacyId, conversationId, orderId, elderId, onEvent} = {}) {
  const [status, setStatus] = useState('connecting')
  const handler = useRef(onEvent)
  handler.current = onEvent
  const key = [role, pharmacyId, conversationId, orderId, elderId].join('|')

  useEffect(() => {
    let socket
    let timer
    let attempts = 0
    let stopped = false
    const channel = typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel(CHANNEL) : null
    const dispatch = event => {
      if (!event || !event.type) return
      const scopes = event.scopes || {}
      if (scopes.role && role && String(scopes.role) !== role) return
      if (scopes.pharmacy_id && pharmacyId && String(scopes.pharmacy_id) !== String(pharmacyId)) return
      if (scopes.conversation_id && conversationId && String(scopes.conversation_id) !== String(conversationId)) return
      if (scopes.order_id && orderId && String(scopes.order_id) !== String(orderId)) return
      if (scopes.elder_id && elderId && String(scopes.elder_id) !== String(elderId)) return
      handler.current?.(event)
    }
    const onLocal = native => dispatch(native.detail)
    window.addEventListener('sahayak:event', onLocal)
    if (channel) channel.onmessage = message => dispatch(message.data)

    const connect = () => {
      if (stopped) return
      const params = new URLSearchParams()
      if (role) params.set('role', role)
      if (pharmacyId) params.set('pharmacy_id', String(pharmacyId))
      if (conversationId) params.set('conversation_id', String(conversationId))
      if (orderId) params.set('order_id', String(orderId))
      if (elderId) params.set('elder_id', String(elderId))
      const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
      try {
        socket = new WebSocket(`${protocol}//${location.host}/ws?${params}`)
      } catch {
        setStatus('offline')
        return
      }
      setStatus(attempts ? 'reconnecting' : 'connecting')
      socket.onopen = () => { attempts = 0; setStatus('online') }
      socket.onmessage = message => {
        try { dispatch(JSON.parse(message.data)) } catch { /* ignore malformed frames */ }
      }
      socket.onclose = () => {
        if (stopped) return
        attempts += 1
        setStatus('offline')
        timer = setTimeout(connect, Math.min(1000 * 2 ** attempts, 12000))
      }
      socket.onerror = () => socket?.close()
    }
    connect()
    return () => {
      stopped = true
      clearTimeout(timer)
      if (socket) socket.close()
      if (channel) channel.close()
      window.removeEventListener('sahayak:event', onLocal)
    }
    // key captures all scope values without re-opening on unrelated renders
  }, [key, role, pharmacyId, conversationId, orderId, elderId])
  return status
}
