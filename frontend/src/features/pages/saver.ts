import type { Doc } from '@/api/pages'

/** What was typed but is not on the server yet, as kept on this device. */
export type Draft = { base: number; title?: string; content?: Doc; at: number }
export type Remote = { version: number; title: string; content: Doc }
export type SaveState = 'saved' | 'dirty' | 'saving' | 'offline' | 'conflict' | 'failed'

export type Transport = {
  send(body: { title?: string; content?: Doc; base_version?: number }): Promise<{ version: number }>
  fetch(): Promise<Remote>
}
export type Store = { read(): Draft | null; write(draft: Draft): void; clear(): void }

const IDLE = 800
const LONGEST = 5000
const KEEP = 250
const RETRY = [2000, 5000, 10_000, 30_000]

/** Equality of JSON values. The server may give the keys of an object back in another order. */
export function same(a: unknown, b: unknown): boolean {
  if (a === b) return true
  if (typeof a !== 'object' || typeof b !== 'object' || a === null || b === null) return false
  if (Array.isArray(a) !== Array.isArray(b)) return false
  const x = Object.keys(a)
  if (x.length !== Object.keys(b).length) return false
  return x.every((k) => k in b && same((a as Record<string, unknown>)[k], (b as Record<string, unknown>)[k]))
}

const codeOf = (error: unknown) => (error as { code?: string } | null)?.code ?? 'unknown'
const statusOf = (error: unknown) => (error as { status?: number } | null)?.status ?? 0

/**
 * Saves a page while it is being written. Typed text is first kept on this device and only forgotten once the
 * server has it: requests go out one at a time, failed ones are repeated, and a change from another window is
 * never overwritten without asking.
 */
export class Saver {
  state: SaveState = 'saved'
  /** The other version while the user decides which one to keep. */
  theirs: Remote | null = null
  /** Gives the current document; asked only when it is needed, because reading a long page takes time. */
  source: (() => Doc) | null = null

  private pending: { title?: string; content?: Doc } = {}
  private sending: { title?: string; content?: Doc } | null = null
  private stale = false
  private running: Promise<void> | null = null
  private idle: ReturnType<typeof setTimeout> | undefined
  private keep: ReturnType<typeof setTimeout> | undefined
  private again: ReturnType<typeof setTimeout> | undefined
  private since = 0
  private attempts = 0
  private listeners = new Set<() => void>()

  constructor(public version: number, private base: Doc, private transport: Transport, private store: Store) {}

  subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => { this.listeners.delete(listener) }
  }
  snapshot = () => this.state
  private set(state: SaveState) {
    if (this.state === state) return
    this.state = state
    for (const l of this.listeners) l()
  }

  /** The text to show: what is being saved, or the last text the server confirmed. */
  get content(): Doc { return this.pending.content ?? this.sending?.content ?? this.base }
  /** A title that is still on its way. */
  get newTitle(): string | undefined { return this.pending.title ?? this.sending?.title }
  private get waiting() { return this.stale || this.pending.title !== undefined || this.pending.content !== undefined }
  get clean() { return !this.waiting && !this.running }

  title(title: string) {
    this.pending.title = title
    this.touched()
  }
  /** The document changed; it is read from `source` when it is time to keep or send it. */
  edited() {
    this.stale = true
    this.touched()
  }
  write(content: Doc) {
    this.stale = false
    this.pending.content = content
    this.touched()
  }

  private touched() {
    this.since ||= Date.now()
    if (this.state === 'saved' || this.state === 'failed') this.set('dirty')
    this.keep ??= setTimeout(() => { this.keep = undefined; this.persist() }, KEEP)
    if (this.state === 'offline' || this.state === 'conflict') return
    clearTimeout(this.idle)
    this.idle = setTimeout(() => void this.flush(), Math.max(0, Math.min(IDLE, this.since + LONGEST - Date.now())))
  }

  private collect() {
    if (this.stale && this.source) {
      this.pending.content = this.source()
      this.stale = false
      // Typed and taken back, or filled in by the editor itself: there is nothing new to save.
      if (!this.sending && same(this.pending.content, this.base)) delete this.pending.content
    }
  }
  /** Puts what is not saved yet into the storage of this device. */
  persist() {
    this.collect()
    if (this.pending.title === undefined && this.pending.content === undefined) return
    this.store.write({ base: this.version, ...this.pending, at: Date.now() })
  }
  /** The editor goes away: take its text while it is still there, then save as usual. */
  detach() {
    this.persist()
    this.source = null
    void this.flush()
  }

  flush(): Promise<void> {
    clearTimeout(this.idle)
    if (this.state === 'conflict') { this.persist(); return Promise.resolve() }
    // Changes made during a request go out right after it.
    if (this.running) return this.running.then(() => (this.waiting && this.state === 'dirty' ? this.flush() : undefined))
    clearTimeout(this.again)
    this.collect()
    if (!this.waiting) {
      if (this.state === 'dirty') this.settle()
      return Promise.resolve()
    }
    this.running = this.push().finally(() => { this.running = null })
    return this.running
  }

  private async push() {
    const body = this.pending
    this.persist()
    this.pending = {}
    this.sending = body
    this.since = 0
    this.set('saving')
    try {
      const out = await this.transport.send(body.content ? { ...body, base_version: this.version } : body)
      this.version = out.version
      this.sending = null
      if (body.content) this.base = body.content
      this.attempts = 0
      this.settle()
    } catch (error) {
      this.sending = null
      this.pending = { ...body, ...this.pending }
      if (codeOf(error) === 'page_conflict') await this.compare()
      else this.failed(error)
    }
  }

  private settle(delay = IDLE) {
    clearTimeout(this.keep)
    this.keep = undefined
    if (this.waiting) {
      this.persist()
      this.set('dirty')
      clearTimeout(this.idle)
      this.idle = setTimeout(() => void this.flush(), delay)
    } else {
      this.store.clear()
      this.set('saved')
    }
  }

  private failed(error: unknown) {
    this.persist()
    const status = statusOf(error)
    // The page is gone or the document is refused: repeating the same request cannot help.
    if (status >= 400 && status < 500 && status !== 401 && status !== 408 && status !== 429) { this.set('failed'); return }
    this.set('offline')
    clearTimeout(this.again)
    this.again = setTimeout(() => void this.flush(), RETRY[Math.min(this.attempts++, RETRY.length - 1)])
  }

  /** Another version is on the server. It is only a conflict when its text is neither ours nor the one we started from. */
  private async compare() {
    let remote: Remote
    try { remote = await this.transport.fetch() } catch (error) { this.failed(error); return }
    this.collect()
    if (same(remote.content, this.pending.content)) {
      this.version = remote.version
      this.base = remote.content
      delete this.pending.content
      this.settle()
    } else if (same(remote.content, this.base)) {
      this.version = remote.version
      this.settle(0)
    } else {
      this.theirs = remote
      this.persist()
      this.set('conflict')
    }
  }

  /** The other version stays in the history of the page, this one becomes current. */
  keepMine() {
    if (!this.theirs) return
    this.version = this.theirs.version
    this.base = this.theirs.content
    this.theirs = null
    this.collect()
    this.set('dirty')
    void this.flush()
  }
  /** Gives the other version to show and the own text, so that the choice can be taken back. */
  takeTheirs(): { theirs: Remote; mine: Doc | undefined } | null {
    if (!this.theirs) return null
    this.collect()
    const theirs = this.theirs
    const mine = this.pending.content
    this.theirs = null
    this.reset(theirs)
    return { theirs, mine }
  }

  /** The page was replaced as a whole, for example by an earlier version. */
  reset(remote: Pick<Remote, 'version' | 'content'>) {
    clearTimeout(this.idle)
    clearTimeout(this.keep)
    clearTimeout(this.again)
    this.keep = undefined
    this.version = remote.version
    this.base = remote.content
    this.pending = {}
    this.stale = false
    this.since = 0
    this.store.clear()
    this.set('saved')
  }

  /** Newer text from the server. Taken only when nothing here is waiting to be saved; tells whether it differs. */
  adopt(remote: Pick<Remote, 'version' | 'content'>): boolean {
    if (!this.clean || this.state === 'conflict' || remote.version <= this.version) return false
    const changed = !same(remote.content, this.base)
    this.version = remote.version
    this.base = remote.content
    return changed
  }

  /** Continues with text that was left on this device, for example because the browser was closed offline. */
  resume(server: Remote): Draft | null {
    const draft = this.store.read()
    if (!draft) return null
    const title = draft.title !== undefined && draft.title !== server.title ? draft.title : undefined
    const content = draft.content && !same(draft.content, server.content) ? draft.content : undefined
    if (title === undefined && !content) { this.store.clear(); return null }
    this.pending = { ...(title === undefined ? {} : { title }), ...(content ? { content } : {}) }
    if (content && draft.base !== server.version) {
      this.theirs = server
      this.set('conflict')
    } else {
      this.set('dirty')
      this.idle = setTimeout(() => void this.flush(), 0)
    }
    return { ...draft, title, content }
  }
}
