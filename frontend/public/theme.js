// Runs before first paint so that the theme never flashes. Kept external because the CSP forbids inline scripts.
;(function () {
  try {
    var saved = localStorage.getItem('orbit.theme') || 'system'
    var dark = saved === 'dark' || (saved === 'system' && matchMedia('(prefers-color-scheme: dark)').matches)
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    document.documentElement.lang = localStorage.getItem('orbit.locale') || 'ru'
  } catch (e) {
    document.documentElement.dataset.theme = 'light'
  }
})()
