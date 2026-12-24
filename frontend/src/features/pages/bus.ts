import { useSyncExternalStore } from 'react'
import type { Doc } from '@/api/pages'

/** What the screen around an open document may ask of its editor: start writing, or show another text. */
export type Handle = { enter(text?: string): void; put(doc: Doc): void }

const editors = new Map<string, Handle>()
const titles = new Map<string, () => void>()
let wanted: { id: string; text?: string } | null = null

export function openEditor(id: string, handle: Handle) {
  editors.set(id, handle)
  // Enter was pressed in the title before the editor had loaded.
  if (wanted?.id === id) { const { text } = wanted; wanted = null; requestAnimationFrame(() => handle.enter(text)) }
  return () => { if (editors.get(id) === handle) editors.delete(id) }
}
export function enterText(id: string, text?: string) {
  const handle = editors.get(id)
  if (handle) handle.enter(text)
  else wanted = { id, text }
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
