import test from 'node:test'
import assert from 'node:assert/strict'

const store = new Map()
globalThis.localStorage = {
  getItem: key => (store.has(key) ? store.get(key) : null),
  setItem: (key, val) => store.set(key, String(val)),
  removeItem: key => store.delete(key),
}
globalThis.window = { dispatchEvent: () => {} }
globalThis.CustomEvent = class { constructor(type) { this.type = type } }

const { LANGUAGES, t } = await import('../src/i18n.js')
const { apiGet, apiPost, apiPut, apiPatch, apiDelete } = await import('../src/api.js')
const { setPrefs, getPrefs } = await import('../src/session.js')

test('i18n exposes English-first and all 11 Sarvam AI languages', () => {
  const codes = LANGUAGES.map(l => l.code)
  assert.equal(codes[0], 'en-IN')
  assert.deepEqual(new Set(codes), new Set([
    'en-IN', 'hi-IN', 'mr-IN', 'bn-IN', 'ta-IN', 'te-IN', 'kn-IN', 'ml-IN', 'gu-IN', 'pa-IN', 'od-IN',
  ]))
  assert.equal(t('listening', 'hi-IN'), 'सुन रहे हैं')
  assert.equal(t('listening', 'ta-IN'), 'Listening')
})

test('api client supports GET, POST, PUT, PATCH and DELETE cleanly', async () => {
  const calls = []
  globalThis.fetch = async (url, config) => {
    calls.push({ url, method: config.method, body: config.body ? JSON.parse(config.body) : null })
    return { ok: true, status: 200, text: async () => JSON.stringify({ ok: true, method: config.method }) }
  }

  await apiGet('/catalog/medicines?q=paracetamol')
  await apiPost('/workspace/customer/1/intake', { quantity: 1 })
  await apiPut('/users/elders/1', { preferred_language: 'hi-IN' })
  await apiPatch('/orders/1', { payment_method: 'UPI_ON_DELIVERY' })
  await apiDelete('/workspace/customer/1/routines/2')

  assert.deepEqual(calls.map(c => c.method), ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'])
  assert.equal(calls[0].url, '/api/catalog/medicines?q=paracetamol')
  assert.deepEqual(calls[2].body, { preferred_language: 'hi-IN' })
  assert.deepEqual(calls[3].body, { payment_method: 'UPI_ON_DELIVERY' })
})

test('session preferences default to English first and persist language shifts', () => {
  assert.equal(getPrefs().language, 'en-IN')
  setPrefs({ language: 'hi-IN' })
  assert.equal(getPrefs().language, 'hi-IN')
  setPrefs({ language: 'en-IN' })
  assert.equal(getPrefs().language, 'en-IN')
})
