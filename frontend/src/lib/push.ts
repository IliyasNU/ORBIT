import { data, http } from '@/api/client'

/** Web Push on this device. The browser asks for permission only after the user has switched it on. */
export const pushSupported = () => 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window

export async function pushState(): Promise<'unsupported' | 'blocked' | 'on' | 'off'> {
  if (!pushSupported()) return 'unsupported'
  if (Notification.permission === 'denied') return 'blocked'
  const worker = await navigator.serviceWorker.getRegistration()
  return (await worker?.pushManager.getSubscription()) ? 'on' : 'off'
}

function bytes(key: string): Uint8Array<ArrayBuffer> {
  const raw = atob((key + '='.repeat((4 - (key.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/'))
  return Uint8Array.from(raw, (c) => c.charCodeAt(0))
}

export async function enablePush(): Promise<boolean> {
  if ((await Notification.requestPermission()) !== 'granted') return false
  const worker = await navigator.serviceWorker.ready
  const { key } = await data(http.GET('/api/push/key'))
  await announce(await worker.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes(key) }))
  return true
}

async function announce(sub: PushSubscription) {
  const json = sub.toJSON() as { endpoint: string; keys: { p256dh: string; auth: string } }
  await data(http.POST('/api/push/subscribe', { body: { endpoint: json.endpoint, keys: json.keys } }))
}

/** The server forgets a device when it is signed out, so the device introduces itself again when the app is opened. */
export async function renewPush() {
  if (!pushSupported() || Notification.permission !== 'granted') return
  const sub = await (await navigator.serviceWorker.getRegistration())?.pushManager.getSubscription()
  if (sub) await announce(sub).catch(() => {})
}

export async function disablePush() {
  const worker = await navigator.serviceWorker.getRegistration()
  const sub = await worker?.pushManager.getSubscription()
  if (!sub) return
  await data(http.POST('/api/push/unsubscribe', { body: { endpoint: sub.endpoint } }))
  await sub.unsubscribe()
}
