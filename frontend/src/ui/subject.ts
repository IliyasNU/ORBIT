import { type SyntheticEvent, useState } from 'react'
import { flushSync } from 'react-dom'

/**
 * One context menu for a whole area instead of one per row: what it is about is read from the element under the pointer, or from the one that has
 * the focus. `find` gives a name for it, or null where the area has no menu of its own.
 */
export function useSubject(find: (el: Element, at: { x: number; y: number }) => string | null, { hold = true }: { hold?: boolean } = {}) {
  const [subject, setSubject] = useState<string | null>(null)
  const byTouch = (e: SyntheticEvent) => { const kind = (e.nativeEvent as PointerEvent).pointerType; return !!kind && kind !== 'mouse' }
  // The menu decides on this very event whether it opens, so it has to know its subject before the event goes on.
  const note = (e: React.MouseEvent | React.PointerEvent) => {
    const next = e.target instanceof Element && (hold || !byTouch(e)) ? find(e.target, { x: e.clientX, y: e.clientY }) : null
    if (next !== subject) flushSync(() => setSubject(next))
  }
  return [subject, { onContextMenuCapture: note, onPointerDownCapture: (e: React.PointerEvent) => { if (byTouch(e)) note(e) } }] as const
}
