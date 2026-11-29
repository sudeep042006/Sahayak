import {getSession} from '../session'
// Device-scoped conversation history. Messages are local to one browser and one conversation.
const key = () => 'sahayak:conversations:v2:'+getSession()?.userId

function read() {
  try {
    const value = JSON.parse(localStorage.getItem(key()) || '{}')
    return value && typeof value === 'object' ? value : {}
  } catch { return {} }
}

function write(all) {
  try { localStorage.setItem(key(), JSON.stringify(all)) } catch { /* storage disabled */ }
  window.dispatchEvent(new CustomEvent('sahayak:conversations'))
  return all
}

export function listConversations() {
  return Object.values(read()).sort((a, b) => new Date(b.updatedAt) - new Date(a.updatedAt))
}

export function getConversation(id) {
  return read()[id] || null
}

export function ensureConversation(id, title = 'New conversation', language = 'en-IN') {
  const all = read()
  if (!all[id]) {
    all[id] = {id, title, language, createdAt: new Date().toISOString(), updatedAt: new Date().toISOString(), archived: false, pinned: false, messages: [], panel: null}
    write(all)
  }
  return all[id]
}

export function patchConversation(id, patch) {
  const all = read()
  if (!all[id]) return null
  all[id] = {...all[id], ...patch, updatedAt: new Date().toISOString()}
  write(all)
  return all[id]
}

export function addMessage(id, message) {
  const conversation = getConversation(id)
  if (!conversation) return null
  return patchConversation(id, {messages: [...conversation.messages, {id: crypto.randomUUID(), at: new Date().toISOString(), ...message}]})
}

export function deleteConversation(id) {
  const all = read()
  delete all[id]
  write(all)
}

export function groupConversations(items, labels) {
  const now = new Date()
  const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  const startYesterday = startToday - 86400000
  const startWeek = startToday - 7 * 86400000
  const groups = [
    {label: labels.pinned || 'Pinned', items: []},
    {label: labels.today, items: []},
    {label: labels.yesterday, items: []},
    {label: labels.previousSeven, items: []},
    {label: labels.older, items: []},
  ]
  for (const item of items) {
    if (item.archived) continue
    const time = new Date(item.updatedAt).getTime()
    if (item.pinned) groups[0].items.push(item)
    else if (time >= startToday) groups[1].items.push(item)
    else if (time >= startYesterday) groups[2].items.push(item)
    else if (time >= startWeek) groups[3].items.push(item)
    else groups[4].items.push(item)
  }
  return groups
    .filter(group => group.items.length)
    .map(group => ({...group, items: [...group.items].sort((a, b) => new Date(b.updatedAt) - new Date(a.updatedAt))}))
}

export function conversationPreview(conversation) {
  const last = conversation.messages?.filter(message => message.role === 'user' || message.role === 'assistant').at(-1)
  return last?.text || 'No messages yet'
}
