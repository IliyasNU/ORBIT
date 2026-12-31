import { create } from 'zustand'
import { useMediaQuery } from '@/lib/media'

type State = {
  sidebar: boolean
  palette: boolean
  capture: null | { text?: string; due?: string; course_id?: string; project_id?: string }
  assistant: boolean
  drawer: boolean
  shortcuts: boolean
  set: (patch: Partial<Omit<State, 'set'>>) => void
}

const saved = typeof localStorage === 'undefined' ? null : localStorage.getItem('orbit.sidebar')

export const useUi = create<State>((set) => ({
  sidebar: saved !== 'hidden',
  palette: false,
  capture: null,
  assistant: false,
  drawer: false,
  shortcuts: false,
  set: (patch) => {
    if (patch.sidebar !== undefined) localStorage.setItem('orbit.sidebar', patch.sidebar ? 'shown' : 'hidden')
    set(patch)
  },
}))
export const ui = () => useUi.getState()

const NARROW = '(min-width: 820px) and (max-width: 959px)'
/** On a tablet held upright the sidebar would take a third of the screen. There it floats above the page and goes away after use. */
export function useSidebar() {
  const floating = useMediaQuery(NARROW)
  const shown = useUi((s) => (floating ? s.drawer : s.sidebar))
  return { floating, shown }
}
export const showSidebar = (show: boolean) => ui().set(matchMedia(NARROW).matches ? { drawer: show } : { sidebar: show })
export const toggleSidebar = () => showSidebar(!(matchMedia(NARROW).matches ? ui().drawer : ui().sidebar))
