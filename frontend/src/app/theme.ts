export type Theme = 'system' | 'light' | 'dark'

const media = typeof matchMedia === 'undefined' ? null : matchMedia('(prefers-color-scheme: dark)')
let current: Theme = 'system'

export function applyTheme(theme: Theme) {
  current = theme
  localStorage.setItem('orbit.theme', theme)
  const dark = theme === 'dark' || (theme === 'system' && media?.matches)
  const root = document.documentElement
  const next = dark ? 'dark' : 'light'
  if (root.dataset.theme === next) return
  // Crossfade the whole page instead of letting every element animate on its own.
  const swap = () => {
    root.dataset.theme = next
    for (const m of document.querySelectorAll('meta[name=theme-color]')) m.setAttribute('content', dark ? '#121316' : '#ffffff')
  }
  if (document.startViewTransition && document.visibilityState === 'visible') document.startViewTransition(swap)
  else swap()
}

media?.addEventListener('change', () => current === 'system' && applyTheme('system'))
