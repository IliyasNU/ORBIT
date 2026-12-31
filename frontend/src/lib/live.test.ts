import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { CLIENT } from '@/api/client'
import { queryClient } from '@/app/query'
import { useLive, useNews, viewsOf } from './live'

class Source extends EventTarget {
  static CLOSED = 2
  static all: Source[] = []
  readyState = 1
  constructor(readonly url: string) { super(); Source.all.push(this) }
  close() { this.readyState = 2 }
  say(name: string, data: object = {}) { act(() => { this.dispatchEvent(new MessageEvent(name, { data: JSON.stringify(data) })) }) }
  static get open() { return Source.all.filter((s) => s.readyState !== 2) }
}
const see = (state: 'visible' | 'hidden') => { vi.spyOn(document, 'visibilityState', 'get').mockReturnValue(state); act(() => { document.dispatchEvent(new Event('visibilitychange')) }) }

let asked: string[]
beforeEach(() => {
  vi.useFakeTimers()
  vi.stubGlobal('EventSource', Source)
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200 })))
  Source.all = []
  asked = []
  for (const name of ['tasks', 'wishlist', 'open']) queryClient.setQueryData([name], 1)
  vi.spyOn(queryClient, 'invalidateQueries').mockImplementation(async (f) => {
    asked.push(...queryClient.getQueryCache().getAll().filter((q) => f!.predicate!(q)).map((q) => String(q.queryKey[0])))
  })
})
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); vi.unstubAllGlobals(); queryClient.clear() })

it('loads only what shows the changed tables', () => {
  expect(viewsOf(['wish_items'])).toEqual(new Set(['trash', 'search', 'wishlist']))
  expect(viewsOf(['wish_items', 'something_new'])).toBeNull()
  renderHook(useNews)
  const [source] = Source.open
  source!.say('hello')
  expect(useLive.getState().live).toBe(true)
  source!.say('change', { tables: ['wish_items'], client: 'phone' })
  vi.advanceTimersByTime(200)
  expect(asked).toEqual(['wishlist'])
})

it('does not load its own changes again', () => {
  renderHook(useNews)
  Source.open[0]!.say('hello')
  Source.open[0]!.say('change', { tables: ['tasks'], client: CLIENT })
  vi.advanceTimersByTime(200)
  expect(asked).toEqual([])
})

it('gives the connection back in the background and catches up afterwards, without opening the app again', () => {
  renderHook(useNews)
  Source.open[0]!.say('hello')
  see('hidden')
  vi.advanceTimersByTime(59_000)
  expect(Source.open).toHaveLength(1)
  vi.advanceTimersByTime(2000)
  expect(Source.open).toHaveLength(0)
  see('visible')
  expect(Source.open).toHaveLength(1)
  Source.open[0]!.say('hello')
  vi.advanceTimersByTime(200)
  expect(asked.sort()).toEqual(['tasks', 'wishlist'])
})

it('closes with the workspace', () => {
  const { unmount } = renderHook(useNews)
  unmount()
  expect(Source.open).toHaveLength(0)
  expect(useLive.getState().live).toBe(false)
})
