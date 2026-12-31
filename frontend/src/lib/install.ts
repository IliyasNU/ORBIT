import { create } from 'zustand'

/** ORBIT as an app of the browser: a window and an icon of its own, on a phone, a tablet or a computer. */
type Prompt = Event & { prompt(): Promise<{ outcome: 'accepted' | 'dismissed' }> }

const useOffer = create<{ prompt: Prompt | null }>(() => ({ prompt: null }))
if (typeof window !== 'undefined') {
  window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); useOffer.setState({ prompt: e as Prompt }) })
  window.addEventListener('appinstalled', () => useOffer.setState({ prompt: null }))
}

export const isInstalled = () => matchMedia('(display-mode: standalone)').matches || (navigator as { standalone?: boolean }).standalone === true
/** Safari installs only by hand. iPads introduce themselves as Macs, but Macs have no touch screen. */
export const isApple = () => /iPhone|iPad/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1)

/** Installs after a click, or null while the browser does not offer it. */
export function useInstall(): (() => void) | null {
  const { prompt } = useOffer()
  return prompt && (() => { void prompt.prompt().then(() => useOffer.setState({ prompt: null })) })
}
