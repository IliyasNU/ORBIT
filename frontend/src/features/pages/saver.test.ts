import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Doc } from '@/api/pages'
import { type Draft, same, Saver } from './saver'

const doc = (text: string): Doc => [{ id: '1', type: 'paragraph', content: text }]
class Problem extends Error { constructor(readonly code: string, readonly status: number) { super(code) } }

function setup(draft?: Draft) {
  const server = { version: 3, title: 'Старое', content: doc('начало') }
  let failure: Problem | null = null
  const sent: { title?: string; content?: Doc; base_version?: number }[] = []
  let kept: Draft | null = draft ?? null
  const store = { read: () => kept, write: (d: Draft) => { kept = structuredClone(d) }, clear: () => { kept = null } }
  const transport = {
    send: vi.fn(async (body: { title?: string; content?: Doc; base_version?: number }) => {
      await new Promise((r) => setTimeout(r, 50))
      if (failure) throw failure
      if (body.content && body.base_version !== server.version) throw new Problem('page_conflict', 409)
      sent.push(structuredClone(body))
      if (body.title !== undefined) server.title = body.title
      if (body.content) { server.content = body.content; server.version += 1 }
      return { version: server.version }
    }),
    fetch: vi.fn(async () => structuredClone(server)),
  }
  const saver = new Saver(3, doc('начало'), transport, store)
  let text = 'начало'
  saver.source = () => doc(text)
  return { saver, server, sent, transport, type: (v: string) => { text = v; saver.edited() }, kept: () => kept, fail: (p: Problem | null) => { failure = p } }
}

beforeEach(() => { vi.useFakeTimers() })
afterEach(() => { vi.useRealTimers() })

describe('saver', () => {
  it('waits for a pause and sends one request with the latest text', async () => {
    const s = setup()
    s.type('а'); s.type('аб'); s.type('абв')
    expect(s.saver.state).toBe('dirty')
    await vi.advanceTimersByTimeAsync(900)
    expect(s.sent).toEqual([{ content: doc('абв'), base_version: 3 }])
    expect(s.saver.state).toBe('saved')
    expect(s.kept()).toBeNull()
  })

  it('does not wait forever while typing goes on', async () => {
    const s = setup()
    for (let i = 0; i < 14; i++) { s.type(`текст ${i}`); await vi.advanceTimersByTimeAsync(500) }
    expect(s.sent.length).toBeGreaterThan(0)
  })

  it('sends what was typed during a request right after it, on top of the new version', async () => {
    const s = setup()
    s.type('раз')
    await vi.advanceTimersByTimeAsync(810)
    s.type('раз два')
    await vi.advanceTimersByTimeAsync(2000)
    expect(s.sent.map((x) => x.base_version)).toEqual([3, 4])
    expect(s.server.content).toEqual(doc('раз два'))
    expect(s.kept()).toBeNull()
  })

  it('keeps the text on the device while the network is down and repeats until it is saved', async () => {
    const s = setup()
    s.fail(new Problem('network', 0))
    s.type('без сети')
    await vi.advanceTimersByTimeAsync(1000)
    expect(s.saver.state).toBe('offline')
    s.type('без сети, ещё')
    await vi.advanceTimersByTimeAsync(300)
    expect(s.kept()?.content).toEqual(doc('без сети, ещё'))
    s.fail(null)
    await vi.advanceTimersByTimeAsync(5000)
    expect(s.server.content).toEqual(doc('без сети, ещё'))
    expect(s.saver.state).toBe('saved')
    expect(s.kept()).toBeNull()
  })

  it('stops and asks when the page changed elsewhere, and can keep the own version', async () => {
    const s = setup()
    s.server.content = doc('из другого окна'); s.server.version = 7
    s.type('моё')
    await vi.advanceTimersByTimeAsync(1000)
    expect(s.saver.state).toBe('conflict')
    expect(s.server.content).toEqual(doc('из другого окна'))
    s.type('моё, продолжение')
    await vi.advanceTimersByTimeAsync(6000)
    expect(s.sent).toEqual([])
    expect(s.kept()?.content).toEqual(doc('моё, продолжение'))
    s.saver.keepMine()
    await vi.advanceTimersByTimeAsync(1000)
    expect(s.server.content).toEqual(doc('моё, продолжение'))
    expect(s.saver.state).toBe('saved')
  })

  it('gives the own text back when the other version is taken', async () => {
    const s = setup()
    s.server.content = doc('другое'); s.server.version = 7
    s.type('моё')
    await vi.advanceTimersByTimeAsync(1000)
    const choice = s.saver.takeTheirs()
    expect(choice?.theirs.content).toEqual(doc('другое'))
    expect(choice?.mine).toEqual(doc('моё'))
    expect(s.saver.version).toBe(7)
    expect(s.kept()).toBeNull()
  })

  it('does not call it a conflict when only the version moved or the texts are equal', async () => {
    const s = setup()
    s.server.version = 9
    s.type('новое')
    await vi.advanceTimersByTimeAsync(2000)
    expect(s.saver.state).toBe('saved')
    expect(s.server.content).toEqual(doc('новое'))

    const lost = setup()
    lost.server.version = 4; lost.server.content = doc('ответ потерялся')
    lost.type('ответ потерялся')
    await vi.advanceTimersByTimeAsync(2000)
    expect(lost.saver.state).toBe('saved')
    expect(lost.saver.version).toBe(4)
  })

  it('continues with a draft left on the device', async () => {
    const s = setup({ base: 3, content: doc('черновик'), at: 0 })
    expect(s.saver.resume(await s.transport.fetch())?.content).toEqual(doc('черновик'))
    await vi.advanceTimersByTimeAsync(200)
    expect(s.server.content).toEqual(doc('черновик'))

    const old = setup({ base: 2, content: doc('черновик'), at: 0 })
    old.saver.resume(await old.transport.fetch())
    expect(old.saver.state).toBe('conflict')

    const done = setup({ base: 2, content: doc('начало'), at: 0 })
    expect(done.saver.resume(await done.transport.fetch())).toBeNull()
    expect(done.kept()).toBeNull()
  })

  it('takes newer text from the server only when nothing is waiting', () => {
    const s = setup()
    expect(s.saver.adopt({ version: 5, content: doc('новее') })).toBe(true)
    s.type('моё')
    expect(s.saver.adopt({ version: 6, content: doc('ещё новее') })).toBe(false)
  })

  it('saves title and text together and reads the editor before it goes away', async () => {
    const s = setup()
    s.saver.title('Новое')
    s.type('последнее слово')
    s.saver.detach()
    await vi.advanceTimersByTimeAsync(100)
    expect(s.sent).toEqual([{ title: 'Новое', content: doc('последнее слово'), base_version: 3 }])
  })

  it('stops repeating when the server refuses the page, but keeps the text', async () => {
    const s = setup()
    s.fail(new Problem('not_found', 404))
    s.type('текст')
    await vi.advanceTimersByTimeAsync(60_000)
    expect(s.saver.state).toBe('failed')
    expect(s.transport.send).toHaveBeenCalledTimes(1)
    expect(s.kept()?.content).toEqual(doc('текст'))
  })
})

describe('same', () => {
  it('ignores the order of keys but not of items', () => {
    expect(same({ a: 1, b: [1, 2] }, { b: [1, 2], a: 1 })).toBe(true)
    expect(same([1, 2], [2, 1])).toBe(false)
    expect(same({ a: undefined }, {})).toBe(false)
    expect(same([], {})).toBe(false)
  })
})
