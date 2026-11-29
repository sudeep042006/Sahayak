import React from 'react'

/** Small, safe markdown renderer for assistant replies. No raw HTML is injected. */
function inline(text, prefix) {
  const parts = []
  const pattern = /(\*\*[^*]+\*\*|\*[^*\n]+\*|`[^`]+`|\[[^\]]+\]\([^)\s]+\))/g
  let cursor = 0
  let match
  let index = 0
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > cursor) parts.push(text.slice(cursor, match.index))
    const token = match[0]
    const key = `${prefix}-inline-${index++}`
    if (token.startsWith('**')) parts.push(<strong key={key}>{token.slice(2, -2)}</strong>)
    else if (token.startsWith('`')) parts.push(<code key={key}>{token.slice(1, -1)}</code>)
    else if (token.startsWith('[')) {
      const split = token.indexOf(']')
      const label = token.slice(1, split)
      const href = token.slice(split + 2, -1)
      const safe = /^https?:\/\//i.test(href)
      parts.push(safe
        ? <a key={key} href={href} target="_blank" rel="noreferrer">{label}</a>
        : <span key={key}>{label}</span>)
    } else parts.push(<em key={key}>{token.slice(1, -1)}</em>)
    cursor = pattern.lastIndex
  }
  if (cursor < text.length) parts.push(text.slice(cursor))
  return parts
}

function cells(line) {
  return line.trim().replace(/^\||\|$/g, '').split('|').map(cell => cell.trim())
}

function isDivider(line) {
  const value = line.trim().replace(/^\||\|$/g, '')
  const cells = value.split('|').map(cell => cell.trim())
  return cells.length > 0 && cells.every(cell => /^:?-{3,}:?$/.test(cell))
}

function isBlockStart(line) {
  const value = line.trim()
  return !value
    || value.startsWith('```')
    || value.startsWith('> ')
    || /^#{1,4}\s/.test(value)
    || /^([-*+]|\d+\.)\s+/.test(value)
    || (value.includes('|') && isDivider(value))
}

export function Markdown({text = ''}) {
  const lines = String(text).replace(/\r\n/g, '\n').split('\n')
  const blocks = []
  let index = 0

  while (index < lines.length) {
    const line = lines[index]
    if (!line.trim()) { index += 1; continue }
    const key = `block-${index}`

    if (line.trim().startsWith('```')) {
      const code = []
      index += 1
      while (index < lines.length && !lines[index].trim().startsWith('```')) code.push(lines[index++])
      index += 1
      blocks.push(<pre key={key}><code>{code.join('\n')}</code></pre>)
      continue
    }

    if (line.includes('|') && index + 1 < lines.length && isDivider(lines[index + 1])) {
      const header = cells(line)
      index += 2
      const rows = []
      while (index < lines.length && lines[index].includes('|') && lines[index].trim()) rows.push(cells(lines[index++]))
      blocks.push(<div className="markdown-table-wrap" key={key}><table className="markdown-table">
        <thead><tr>{header.map((cell, cellIndex) => <th key={cellIndex}>{inline(cell, `${key}-h${cellIndex}`)}</th>)}</tr></thead>
        <tbody>{rows.map((row, rowIndex) => <tr key={rowIndex}>{header.map((_, cellIndex) => <td key={cellIndex}>{inline(row[cellIndex] || '', `${key}-${rowIndex}-${cellIndex}`)}</td>)}</tr>)}</tbody>
      </table></div>)
      continue
    }

    const heading = line.trim().match(/^(#{1,4})\s+(.*)$/)
    if (heading) {
      const Level = `h${Math.min(heading[1].length + 1, 4)}`
      blocks.push(<Level key={key}>{inline(heading[2], key)}</Level>)
      index += 1
      continue
    }

    if (line.trim().startsWith('> ')) {
      const quote = []
      while (index < lines.length && lines[index].trim().startsWith('> ')) quote.push(lines[index++].trim().slice(2))
      blocks.push(<blockquote key={key}>{quote.map((item, itemIndex) => <React.Fragment key={itemIndex}>{itemIndex > 0 && <br/>}{inline(item, `${key}-${itemIndex}`)}</React.Fragment>)}</blockquote>)
      continue
    }

    const listMatch = line.trim().match(/^([-*+]|\d+\.)\s+(.*)$/)
    if (listMatch) {
      const ordered = /\d/.test(listMatch[1])
      const items = []
      while (index < lines.length) {
        const current = lines[index].trim().match(/^([-*+]|\d+\.)\s+(.*)$/)
        if (!current || /\d/.test(current[1]) !== ordered) break
        items.push(inline(current[2], `${key}-${items.length}`))
        index += 1
      }
      const List = ordered ? 'ol' : 'ul'
      blocks.push(<List key={key}>{items.map((item, itemIndex) => <li key={itemIndex}>{item}</li>)}</List>)
      continue
    }

    const paragraph = []
    while (index < lines.length && lines[index].trim() && !isBlockStart(lines[index])) paragraph.push(lines[index].trim()), index += 1
    if (paragraph.length) {
      blocks.push(<p key={key}>{paragraph.map((item, itemIndex) => <React.Fragment key={itemIndex}>{itemIndex > 0 && <br/>}{inline(item, `${key}-p${itemIndex}`)}</React.Fragment>)}</p>)
    } else { index += 1 }
  }

  return <div className="message-markdown">{blocks}</div>
}

export default Markdown
