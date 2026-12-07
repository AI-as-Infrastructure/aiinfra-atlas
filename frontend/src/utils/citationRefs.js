// IEEE-style in-text references ([3], [3][7], [3, 7], [3-5]) in a rendered
// answer, linked to the answer's numbered citation list. Shared by the chat
// view and the inter-rater playback so both number citations identically.

const CITE_REF_RE = /\[(\d{1,2}(?:\s*[,–-]\s*\d{1,2})*)\]/g

export function expandCiteNumbers(group) {
  const numbers = []
  for (const part of group.split(',')) {
    const range = part.split(/[–-]/).map(s => parseInt(s.trim(), 10))
    if (range.length === 2 && range[1] >= range[0] && range[1] - range[0] <= 30) {
      for (let n = range[0]; n <= range[1]; n++) numbers.push(n)
    } else if (range.length === 1 && !Number.isNaN(range[0])) {
      numbers.push(range[0])
    }
  }
  return numbers
}

// html must already be sanitized. Links are built as DOM nodes, so titleFor's
// text needs no escaping. Text inside links and code is left alone, and a
// reference with any number outside 1..count stays plain text.
export function linkCitationRefs(html, count, titleFor) {
  if (!html || !count) return html
  const doc = new DOMParser().parseFromString(`<body>${html}</body>`, 'text/html')
  const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT)
  const textNodes = []
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (node.data.includes('[') && !node.parentElement.closest('a, code, pre')) textNodes.push(node)
  }
  for (const node of textNodes) {
    const frag = doc.createDocumentFragment()
    let last = 0
    for (const match of node.data.matchAll(CITE_REF_RE)) {
      const numbers = expandCiteNumbers(match[1])
      if (!numbers.length || numbers.some(n => n < 1 || n > count)) continue
      frag.append(node.data.slice(last, match.index))
      for (const n of numbers) {
        const link = doc.createElement('a')
        link.href = '#'
        link.className = 'cite-ref'
        link.dataset.cite = String(n)
        link.title = titleFor(n)
        link.textContent = `[${n}]`
        frag.append(link)
      }
      last = match.index + match[0].length
    }
    if (last === 0) continue
    frag.append(node.data.slice(last))
    node.replaceWith(frag)
  }
  return doc.body.innerHTML
}

// Citation number of a clicked in-text reference, or null for any other click.
export function citeRefNumber(event) {
  const link = event.target.closest('a.cite-ref')
  if (!link) return null
  event.preventDefault()
  return Number(link.dataset.cite)
}
