import { create } from 'zustand'
import { en } from './en'
import { ru } from './ru'

export type Locale = 'ru' | 'en'
/** Russian is the source of truth; English must provide exactly the same shape. */
export type Dictionary = typeof ru

const dictionaries: Record<Locale, Dictionary> = { ru, en }

const initial: Locale = (() => {
  const saved = typeof localStorage === 'undefined' ? null : localStorage.getItem('orbit.locale')
  return saved === 'en' ? 'en' : 'ru'
})()

export const useLocaleStore = create<{ locale: Locale; set: (l: Locale) => void }>((set) => ({
  locale: initial,
  set: (locale) => {
    localStorage.setItem('orbit.locale', locale)
    document.documentElement.lang = locale
    set({ locale })
  },
}))

export const useLocale = () => useLocaleStore((s) => s.locale)
export const useT = (): Dictionary => dictionaries[useLocale()]
/** For code outside of React components. */
export const t = (): Dictionary => dictionaries[useLocaleStore.getState().locale]
