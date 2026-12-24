import { useEffect, useRef } from 'react'

/** Keys are matched by physical position (`KeyK`), so shortcuts work with the Russian layout too. */
type Handler = (e: KeyboardEvent) => void
export type Bindings = Record<string, Handler>

const editable = (el: EventTarget | null) =>
  el instanceof HTMLElement && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName))

function combo(e: KeyboardEvent): string {
  const parts: string[] = []
  if (e.metaKey || e.ctrlKey) parts.push('mod')
  if (e.altKey) parts.push('alt')
  if (e.shiftKey) parts.push('shift')
  const code = e.code.replace(/^Key/, '').replace(/^Digit/, '').toLowerCase()
  parts.push({ bracketleft: '[', bracketright: ']', slash: '/', escape: 'esc' }[code] ?? code)
  return parts.join('+')
}

let pending: { key: string; at: number } | null = null

/** `{ 'mod+k': …, 'g t': … }`. Plain letters are ignored while typing and while a dialog is open. */
export function useHotkeys(bindings: Bindings, enabled = true) {
  const ref = useRef(bindings)
  ref.current = bindings
  useEffect(() => {
    if (!enabled) return
    const onKey = (e: KeyboardEvent) => {
      // What the focused element has dealt with is done: an arrow key in a list is not also a shortcut.
      if (e.repeat || e.isComposing || e.defaultPrevented) return
      const key = combo(e)
      const plain = !key.includes('mod+')
      if (plain && (editable(e.target) || document.querySelector('[role=dialog][data-state=open],[role=menu][data-state=open],[role=listbox]'))) return
      const sequence = pending && Date.now() - pending.at < 900 ? `${pending.key} ${key}` : null
      const handler = (sequence && ref.current[sequence]) || ref.current[key]
      if (handler) {
        e.preventDefault()
        pending = null
        handler(e)
      } else if (plain && key.length === 1) {
        pending = { key, at: Date.now() }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [enabled])
}
