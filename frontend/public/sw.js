// Service worker: notifications, and an application that opens without a connection and shows what it knew last.
const SHELL = 'orbit-shell-v1'
const DATA = 'orbit-data-v1' // emptied by the page when somebody signs out
// What one looks up on the way: the day, the week, tasks, courses, pages. Everything else needs the server.
const ID = '[0-9a-f-]{36}'
const KEPT = new RegExp(`^/api/(open|me|today|focus|blocks|events|tasks|courses|projects|areas|terms|habits|goals|plan/(status|draft)|(tasks|courses|projects|pages)/${ID}|tasks/${ID}/blocks|pages/tree|materials)$`)

async function keep(name, key, response, limit) {
  const cache = await caches.open(name)
  await cache.put(key, response)
  const keys = await cache.keys()
  await Promise.all(keys.slice(0, Math.max(0, keys.length - limit)).map((k) => cache.delete(k)))
}

/** The server's answer if it can be reached, else the last one, marked as such. */
async function answer(event) {
  const { request } = event
  // Opening the application is a POST without parameters; its answer is kept under the same address.
  const key = request.method === 'POST' ? new Request('/api/open') : request
  try {
    const response = await fetch(request)
    if (response.ok) event.waitUntil(keep(DATA, key, response.clone(), 120))
    return response
  } catch (error) {
    const known = await (await caches.open(DATA)).match(key, { ignoreVary: true })
    if (!known) throw error
    const headers = new Headers(known.headers)
    headers.set('x-orbit-saved', known.headers.get('date') || '')
    return new Response(await known.blob(), { status: 200, headers })
  }
}

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.add(new Request('/', { cache: 'reload' }))).then(() => self.skipWaiting()))
})

self.addEventListener('activate', (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== SHELL && k !== DATA).map((k) => caches.delete(k)))).then(() => self.clients.claim()))
})

self.addEventListener('fetch', (event) => {
  const { request } = event
  const url = new URL(request.url)
  if (url.origin !== location.origin) return
  if (url.pathname.startsWith('/api/')) {
    if (KEPT.test(url.pathname) && (request.method === 'GET') !== (url.pathname === '/api/open')) event.respondWith(answer(event))
    return
  }
  if (request.method !== 'GET') return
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
        if (response.ok) event.waitUntil(keep(SHELL, request, response.clone(), 200))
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
