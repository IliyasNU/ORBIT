// Service worker: notifications, and an application shell that opens without a connection.
const SHELL = 'orbit-shell-v1'

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.add(new Request('/', { cache: 'reload' }))).then(() => self.skipWaiting()))
})

self.addEventListener('activate', (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== SHELL).map((k) => caches.delete(k)))).then(() => self.clients.claim()))
})

self.addEventListener('fetch', (event) => {
  const { request } = event
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== location.origin || url.pathname.startsWith('/api/')) return
  if (request.mode === 'navigate') {
    // Always prefer the current version; the cached one is only for when there is no network.
    event.respondWith(
      fetch(request).then((response) => {
        if (response.ok) { const copy = response.clone(); event.waitUntil(caches.open(SHELL).then((c) => c.put('/', copy))) }
        return response
      }).catch(() => caches.match('/')),
    )
  } else if (url.pathname.startsWith('/assets/')) {
    // Built files never change under the same name.
    event.respondWith(
      caches.match(request).then((hit) => hit || fetch(request).then((response) => {
        if (response.ok) { const copy = response.clone(); event.waitUntil(caches.open(SHELL).then((c) => c.put(request, copy))) }
        return response
      })),
    )
  }
})

self.addEventListener('push', (event) => {
  let message = {}
  try { message = event.data ? event.data.json() : {} } catch { return }
  event.waitUntil(self.registration.showNotification(message.title || 'ORBIT', {
    body: message.body || '', tag: message.tag, icon: '/icon-192.png', badge: '/badge-96.png', data: { link: message.link || '/' },
  }))
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const target = new URL(event.notification.data?.link || '/', location.origin)
  if (target.origin !== location.origin) return
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    const open = windows.find((w) => new URL(w.url).origin === location.origin)
    if (open) { await open.focus(); open.postMessage({ type: 'open', link: target.pathname + target.search }) } else await self.clients.openWindow(target.href)
  })())
})
