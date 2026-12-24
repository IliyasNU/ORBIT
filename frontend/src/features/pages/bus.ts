import { useSyncExternalStore } from 'react'
import type { Doc } from '@/api/pages'

/** What the screen around an open document may ask of its editor: start writing, or show another text. */
export type Handle = { enter(text?: string, typed?: string): void; put(doc: Doc): void }

const editors = new Map<string, Handle>()
const titles = new Map<string, () => void>()
let wanted: { id: string; text?: string; typed: string } | null = null

export function openEditor(id: string, handle: Handle) {
  editors.set(id, handle)
  // Enter was pressed in the title before the editor had loaded.
  if (wanted?.id === id) requestAnimationFrame(() => { const { text, typed } = wanted ?? { typed: '' }; wanted = null; handle.enter(text, typed) })
  return () => { if (editors.get(id) === handle) editors.delete(id) }
}
export function enterText(id: string, text?: string) {
  const handle = editors.get(id)
  if (handle) handle.enter(text)
  else wanted = { id, text, typed: '' }
}
/** What is typed between Enter in the title and the arrival of the editor belongs to the text. Says whether it was taken. */
export function typeAhead(id: string, input: { text?: string | null; back?: boolean }): boolean {
  if (wanted?.id !== id) return false
  wanted.typed = input.back ? wanted.typed.slice(0, -1) : wanted.typed + (input.text ?? '')
  return true
}
export const putDoc = (id: string, doc: Doc) => editors.get(id)?.put(doc)

export function openTitle(id: string, focus: () => void) {
  titles.set(id, focus)
  return () => { if (titles.get(id) === focus) titles.delete(id) }
}
export const enterTitle = (id: string) => titles.get(id)?.()

/** Pages whose text was touched since they were opened: what helps to begin goes away with the first letter. */
const touched = new Set<string>()
const watching = new Set<() => void>()
export function beganWriting(id: string) {
  if (touched.has(id)) return
  touched.add(id)
  for (const tell of watching) tell()
}
export const useBegan = (id: string) => useSyncExternalStore((tell) => { watching.add(tell); return () => { watching.delete(tell) } }, () => touched.has(id))
