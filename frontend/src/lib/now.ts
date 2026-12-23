import { startOfDay } from 'date-fns'
import { useSyncExternalStore } from 'react'

let current = Date.now()
const listeners = new Set<() => void>()
let timer: ReturnType<typeof setInterval> | undefined

function tick() {
  current = Date.now()
  for (const l of listeners) l()
}
function subscribe(cb: () => void) {
  listeners.add(cb)
  timer ??= setInterval(tick, 20_000)
  document.addEventListener('visibilitychange', tick)
  return () => {
    listeners.delete(cb)
    if (!listeners.size) {
      clearInterval(timer)
      timer = undefined
      document.removeEventListener('visibilitychange', tick)
    }
  }
}

/** Shared clock: every component re-renders on the same tick, three times a minute. */
export function useNow(): Date {
  return new Date(useSyncExternalStore(subscribe, () => current))
}

/** Changes only at midnight, so lists do not re-render all day. */
export function useToday(): Date {
  const day = useSyncExternalStore(subscribe, () => startOfDay(current).getTime())
  return new Date(day)
}
