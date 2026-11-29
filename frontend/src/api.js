// Thin, cancellable HTTP client for the Sahayak FastAPI backend.
const BASE = '/api'

export class ApiError extends Error {
  constructor(message, status, details) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.details = details
  }
}

function friendly(status, detail) {
  if (typeof detail === 'string' && detail.trim()) return detail
  if (Array.isArray(detail) && detail.length) {
    return detail.map(item => item?.msg || 'Invalid value').join('; ')
  }
  if (status === 0) return 'Cannot reach the Sahayak server. Check your connection.'
  if (status === 401) return 'Your session ended. Please sign in again.'
  if (status === 403) return 'You do not have permission for this action.'
  if (status === 404) return 'The requested record was not found.'
  if (status >= 500) return 'The server is temporarily unavailable. Please retry.'
  return 'The request could not be completed.'
}

export async function request(endpoint, options = {}) {
  const { method = 'GET', body, signal, headers = {}, idempotencyKey } = options
  const config = { method, signal, headers: { Accept: 'application/json', ...headers } }
  const isForm = typeof FormData !== 'undefined' && body instanceof FormData
  if (body !== undefined && !isForm) {
    config.headers['Content-Type'] = 'application/json'
    config.body = JSON.stringify(body)
  } else if (isForm) {
    config.body = body
  }
  if (idempotencyKey) config.headers['Idempotency-Key'] = idempotencyKey
  let response
  try {
    response = await fetch(BASE + endpoint, config)
  } catch (error) {
    if (error?.name === 'AbortError') throw error
    throw new ApiError(friendly(0), 0)
  }
  const text = await response.text()
  let data = null
  if (text) {
    try { data = JSON.parse(text) } catch { data = null }
  }
  if (!response.ok) {
    throw new ApiError(friendly(response.status, data?.detail), response.status, data)
  }
  return data
}

// Legacy compatibility: api('/path', payload) performs a POST.
export async function api(endpoint, payload) {
  return request(endpoint, payload === undefined ? { method: 'GET' } : { method: 'POST', body: payload })
}

export const apiGet = (endpoint, options) => request(endpoint, { ...options, method: 'GET' })
export const apiPost = (endpoint, body, options) => request(endpoint, { ...options, method: 'POST', body })
export const apiPut = (endpoint, body, options) => request(endpoint, { ...options, method: 'PUT', body })
export const apiPatch = (endpoint, body, options) => request(endpoint, { ...options, method: 'PATCH', body })
export const apiDelete = (endpoint, options) => request(endpoint, { ...options, method: 'DELETE' })

export const money = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 })
export const moneyExact = new Intl.NumberFormat('en-IN', {
  style: 'currency', currency: 'INR', minimumFractionDigits: 2, maximumFractionDigits: 2,
})
export const statusLabel = value => String(value || '').toLowerCase().replaceAll('_', ' ').replace(/\b\w/g, c => c.toUpperCase())
export const formatTime = value => value ? new Date(value).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) : '—'
export const formatDate = value => value ? new Date(value).toLocaleDateString([], { day: 'numeric', month: 'short', year: 'numeric' }) : '—'
export function errorMessage(error) {
  if (error?.name === 'AbortError') return ''
  return error?.message || 'Something went wrong. Please try again.'
}
