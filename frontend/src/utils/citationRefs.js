// IEEE-style in-text references ([3], [3][7], [3, 7], [3-5]) in a rendered
// answer, linked to the answer's numbered citation list. Shared by the chat
// view and the inter-rater playback so both number citations identically.
//
// The model cites by context position, so an answer may open with [19].
// Display numbers follow IEEE order instead: cited documents in order of first
// appearance, then uncited documents in context order. Only the labels change:
// the stored answer and citation list keep context numbering, and the display
// order is recomputable from the stored answer with citationOrder().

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

function parse(html) {
  return new DOMParser().parseFromString(`<body>${html}</body>`, 'text/html')
}

// Text nodes that may hold references: not inside links or code.
function refTextNodes(doc) {
  const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT)
  const nodes = []
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (node.data.includes('[') && !node.parentElement.closest('a, code, pre')) nodes.push(node)
  }
  return nodes
}

// Valid references in a text node: a reference with any number outside
// 1..count is not a reference.
function* refsIn(node, count) {
  for (const match of node.data.matchAll(CITE_REF_RE)) {
    const numbers = expandCiteNumbers(match[1])
    if (numbers.length && numbers.every(n => n >= 1 && n <= count)) yield { match, numbers }
  }
}

// Context numbers in display order. html must already be sanitized.
export function citationOrder(html, count) {
  const order = []
  if (html && count) {
    for (const node of refTextNodes(parse(html))) {
      for (const { numbers } of refsIn(node, count)) {
        for (const n of numbers) if (!order.includes(n)) order.push(n)
      }
    }
  }
  for (let n = 1; n <= count; n++) if (!order.includes(n)) order.push(n)
  return order
}

// html must already be sanitized; order is citationOrder()'s result. Links are
// built as DOM nodes, so titleFor's text needs no escaping. Each link shows the
// display number and carries the context number in data-cite.
export function linkCitationRefs(html, order, titleFor) {
  const count = order.length
  if (!html || !count) return html
  const doc = parse(html)
  for (const node of refTextNodes(doc)) {
    const frag = doc.createDocumentFragment()
    let last = 0
    for (const { match, numbers } of refsIn(node, count)) {
      frag.append(node.data.slice(last, match.index))
      for (const n of numbers) {
        const shown = order.indexOf(n) + 1
        const link = doc.createElement('a')
        link.href = '#'
        link.className = 'cite-ref'
        link.dataset.cite = String(n)
        link.title = titleFor(n, shown)
        link.textContent = `[${shown}]`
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

// Context number of a clicked in-text reference, or null for any other click.
export function citeRefNumber(event) {
  const link = event.target.closest('a.cite-ref')
  if (!link) return null
  event.preventDefault()
  return Number(link.dataset.cite)
}

// Citations in display order, each with its display number, for the lists.
export function orderedCitations(citations, order) {
  return order.map((n, i) => ({ citation: citations[n - 1], n: i + 1 }))
}
