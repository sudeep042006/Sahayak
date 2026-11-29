export async function api(endpoint, payload) {
  const response = await fetch('/api' + endpoint, payload === undefined ? undefined : {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload),
  })
  const data = await response.json().catch(() => null)
  if (!response.ok || data === null) {
    throw new Error(typeof data?.detail === 'string' ? data.detail : 'The Sahayak server could not complete this request.')
  }
  return data
}
export const money = new Intl.NumberFormat('en-IN', {style: 'currency', currency: 'INR', maximumFractionDigits: 2})
export const statusLabel = value => value.toLowerCase().replaceAll('_', ' ')
