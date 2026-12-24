import { createExtension } from '@blocknote/core'
import type { Node } from 'prosemirror-model'
import { type EditorState, Plugin, PluginKey, TextSelection } from 'prosemirror-state'
import { Decoration, DecorationSet, type EditorView } from 'prosemirror-view'

/**
 * Formulas are ordinary text between dollar signs. The document keeps the text, so search, history, Markdown and other
 * programs understand it; the editor draws it wherever the cursor is not. The server reads the same pattern.
 */
const MATH = /\$\$([^$]+)\$\$|\$(?=[^\s$])([^$\n]*)(?<=[^\s$])\$(?!\d)/g

export type Formula = { from: number; to: number; tex: string; display: boolean }

/** Formulas of one line of text. An amount of money such as "$5 and $10" is not one. */
export function formulas(text: string): Formula[] {
  return [...text.matchAll(MATH)].flatMap((m) => {
    const tex = (m[1] ?? m[2] ?? '').trim()
    return tex ? [{ from: m.index, to: m.index + m[0].length, tex, display: m[1] !== undefined }] : []
  })
}

const seen = new WeakMap<Node, Formula[]>()
/** Positions count from the beginning of the line's content. Unchanged lines are never looked at twice. */
function formulasIn(line: Node): Formula[] {
  let found = seen.get(line)
  if (!found) {
    let text = ''
    // One character for every position, whatever stands there; code is not mathematics.
    line.forEach((child) => { text += child.isText ? (child.marks.some((m) => m.type.name === 'code') ? '\ufffc'.repeat(child.nodeSize) : child.text!) : (child.type.name === 'hardBreak' ? '\n' : '\ufffc').padEnd(child.nodeSize, '\ufffc') })
    seen.set(line, (found = text.includes('$') ? formulas(text) : []))
  }
  return found
}

type Katex = typeof import('katex').default
let katex: Katex | null = null
let loading: Promise<unknown> | null = null
const load = () => (loading ??= Promise.all([import('katex'), import('katex/dist/katex.min.css')]).then(([m]) => { katex = m.default }, () => { loading = null }))

function draw(tex: string, display: boolean, className: string): HTMLElement {
  const el = document.createElement('span')
  el.className = className
  el.contentEditable = 'false'
  katex!.render(tex, el, { displayMode: display, throwOnError: false, errorColor: 'var(--ink-3)', maxSize: 20, maxExpand: 200 })
  return el
}

const key = new PluginKey<boolean>('math')

function decorate(state: EditorState, writing: boolean): DecorationSet {
  if (!katex) return DecorationSet.empty
  const { from: a, to: b } = state.selection
  const out: Decoration[] = []
  state.doc.descendants((node, pos) => {
    if (!node.isTextblock) return true
    if (node.type.spec.code) return false
    for (const x of formulasIn(node)) {
      const [from, to] = [pos + 1 + x.from, pos + 1 + x.to]
      if (writing && a <= to && b >= from) {
        out.push(Decoration.inline(from, to, { class: 'math-source' }))
        if (a === b) out.push(Decoration.widget(to, () => { const box = document.createElement('span'); box.className = 'math-preview'; box.contentEditable = 'false'; box.append(draw(x.tex, false, 'math')); return box }, { side: 1, key: `preview ${x.tex}`, ignoreSelection: true }))
      } else {
        const open = (view: EditorView, at: () => number | undefined) => {
          const el = draw(x.tex, x.display, x.display ? 'math math-display' : 'math')
          el.addEventListener('mousedown', (e) => {
            const start = at()
            if (!view.editable || start === undefined) return
            e.preventDefault()
            view.dispatch(view.state.tr.setSelection(TextSelection.create(view.state.doc, start + x.to - x.from - (x.display ? 2 : 1))))
            view.focus()
          })
          return el
        }
        out.push(Decoration.widget(from, open, { side: -1, key: `${x.display} ${x.tex}`, ignoreSelection: true }), Decoration.inline(from, to, { class: 'math-hidden' }))
      }
    }
    return false
  })
  return DecorationSet.create(state.doc, out)
}

/** The formula the cursor stands in, with its closing dollar still ahead. */
function around(state: EditorState): { end: number; tex: number } | null {
  const { $from, empty } = state.selection
  if (!empty || !$from.parent.isTextblock || $from.parent.type.spec.code) return null
  const at = $from.parentOffset
  const x = formulasIn($from.parent).find((f) => f.from < at && at < f.to)
  return x ? { end: $from.start() + x.to, tex: $from.start() + x.to - (x.display ? 2 : 1) } : null
}
const leave = (view: EditorView, to: number) => { view.dispatch(view.state.tr.setSelection(TextSelection.create(view.state.doc, to)).scrollIntoView()); return true }

const hasMath = (doc: Node) => { let found = false; doc.descendants((n) => { if (!found && n.isTextblock && !n.type.spec.code) found = formulasIn(n).length > 0; return !found }); return found }

export const mathExtension = createExtension(() => ({
  key: 'math',
  prosemirrorPlugins: [
    new Plugin<boolean>({
      key,
      // Whether somebody is writing: a formula under a cursor that is not in the text stays drawn.
      state: { init: () => false, apply: (tr, old) => (tr.getMeta(key) as boolean | undefined) ?? old },
      props: {
        // The closing dollar is already there: typing it, or Enter, steps out of the formula instead of breaking it.
        handleTextInput(view, _from, _to, text) {
          const x = text === '$' && around(view.state)
          return x && view.state.selection.from >= x.tex ? leave(view, x.end) : false
        },
        handleKeyDown(view, event) {
          const x = event.key === 'Enter' && !event.shiftKey && !event.isComposing && around(view.state)
          return x ? leave(view, x.end) : false
        },
        decorations(state) { return decorate(state, key.getState(state) ?? false) },
        handleDOMEvents: {
          focus: (view) => { view.dispatch(view.state.tr.setMeta(key, true)); return false },
          blur: (view) => { view.dispatch(view.state.tr.setMeta(key, false)); return false },
        },
      },
      view(view) {
        const wake = () => { if (!katex && hasMath(view.state.doc)) void load().then(() => { if (!view.isDestroyed) view.dispatch(view.state.tr.setMeta(key, view.hasFocus())) }) }
        wake()
        return { update: (_, before) => { if (!katex && !before.doc.eq(view.state.doc)) wake() } }
      },
    }),
  ],
}))

/** Puts an empty formula at the cursor, ready to be typed over. */
export function insertFormula(view: EditorView) {
  const { from, to } = view.state.selection
  const tr = view.state.tr.insertText('$x$', from, to)
  view.dispatch(tr.setSelection(TextSelection.create(tr.doc, from + 1, from + 2)))
  view.focus()
}
