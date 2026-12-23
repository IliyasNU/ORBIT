import { create } from 'zustand'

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
