import type { Doc } from '@/api/pages'

type Block = Record<string, unknown>
const TEXT = new Set(['paragraph', 'heading', 'quote', 'bulletListItem', 'numberedListItem', 'checkListItem', 'toggleListItem', 'codeBlock', 'callout'])
const OTHER = new Set(['divider', 'table', 'image', 'file', 'video', 'audio', 'taskView', 'pageLink'])

/** Text of a block or of a part of it, without formatting. */
export function textOf(content: unknown): string {
  if (typeof content === 'string') return content
  if (Array.isArray(content)) return content.map(textOf).join('')
  if (!content || typeof content !== 'object') return ''
  const c = content as Record<string, unknown>
  if (typeof c.text === 'string') return c.text
  if (Array.isArray(c.rows)) return c.rows.map((r) => ((r as Block).cells as unknown[] | undefined ?? []).map(textOf).join(' ')).join('\n')
  return textOf(c.content)
}

/** The task a line stands for, when the line is a link to it. */
export function taskOf(content: unknown): string | null {
  if (!Array.isArray(content)) return null
  for (const part of content as Block[]) {
    const id = part?.type === 'link' && /\/tasks\/([\w-]{36})/.exec(String(part.href))?.[1]
    if (id) return id
  }
  return null
}

const inline = (content: unknown): unknown =>
  Array.isArray(content) ? content.map((c: Block) => (c?.type === 'text' || c?.type === 'link' ? c : { type: 'text', text: textOf(c), styles: {} })).filter((c) => textOf(c)) : content

/** Makes a document safe to open: blocks this version does not know turn into paragraphs with their text. */
export function fit(doc: Doc): Doc {
  return doc.filter((b) => b && typeof b === 'object' && typeof b.type === 'string').map((b) => {
    const children = Array.isArray(b.children) ? fit(b.children as Doc) : []
    if (TEXT.has(b.type as string)) return { ...b, content: b.type === 'codeBlock' ? textOf(b.content) : inline(b.content), children }
    if (OTHER.has(b.type as string)) return { ...b, children }
    const props = (b.props ?? {}) as Record<string, unknown>
    const text = textOf(b.content) || [props.title, props.name, props.url].find((x) => typeof x === 'string' && x) || ''
    return { id: b.id, type: 'paragraph', content: text, children }
  })
}

/** An empty page is an empty list, not a list with an empty paragraph. */
export function tidy(doc: Doc): Doc {
  const blank = (b: Block) => b.type === 'paragraph' && !textOf(b.content) && !(b.children as unknown[] | undefined)?.length
  return doc.every(blank) ? [] : doc
}

/** The address a typed text stands for: links, e-mail addresses and bare domains; anything else is a search. */
export function asAddress(text: string): string | null {
  const s = text.trim()
  if (!s || /\s/.test(s)) return null
  if (/^(https?:\/\/|mailto:|tel:|\/(p|courses|projects|roadmaps|tasks)\/)./i.test(s)) return s
  if (/^[^@/]+@[^@/]+\.[^@/.]{2,}$/.test(s)) return `mailto:${s}`
  return /^[\p{L}\d-]+(\.[\p{L}\d-]+)*\.\p{L}{2,}(:\d+)?([/?#].*)?$/u.test(s) ? `https://${s}` : null
}

const LATIN = "qwertyuiop[]asdfghjkl;'zxcvbnm,.`"
const RUSSIAN = 'йцукенгшщзхъфывапролджэячсмитьбюё'
/** The same keys in the other keyboard layout: "cgbcjr" is "список" typed without switching. */
export function otherLayout(text: string): string {
  return [...text.toLowerCase()].map((c) => {
    const at = LATIN.indexOf(c)
    if (at >= 0) return RUSSIAN[at]
    const back = RUSSIAN.indexOf(c)
    return back >= 0 ? LATIN[back] : c
  }).join('')
}
