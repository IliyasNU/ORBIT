import { readdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { type APIRequestContext, test as base, expect, type Page } from '@playwright/test'

export { expect }

/** Monday 08:00 in Almaty, the first teaching day of the sample semester. */
export const START = '2027-01-18T08:00:00+05:00'

const folder = fileURLToPath(new URL('../../samples/', import.meta.url))
/** Five syllabi, a timetable, a roadmap and a project, as a student would have them. */
export const documents = readdirSync(folder).filter((f) => /^(syllabus|timetable|roadmap|project).*\.(pdf|docx|md|txt|xlsx)$/.test(f)).map((f) => folder + f)

type Json = any

export class Api {
  now = START
  constructor(private request: APIRequestContext) {}
  async call(method: string, path: string, data?: unknown, more: object = {}): Promise<Json> {
    const r = await this.request.fetch(path, { method, headers: { 'X-Orbit-Now': this.now }, ...(data === undefined ? {} : { data }), ...more })
    if (!r.ok()) throw new Error(`${method} ${path}: ${r.status()} ${await r.text()}`)
    return r.status() === 204 ? null : r.json()
  }
  get = (path: string) => this.call('GET', path)
  post = (path: string, data: unknown = {}) => this.call('POST', path, data)
  patch = (path: string, data: unknown) => this.call('PATCH', path, data)
  blocks = (from: string, to: string) => this.get(`/api/blocks?start=${from}T00:00:00%2B05:00&end=${to}T00:00:00%2B05:00`)
  events = (from: string, to: string) => this.get(`/api/events?start=${from}T00:00:00%2B05:00&end=${to}T00:00:00%2B05:00`)

  async register(name = 'Данияр', locale = 'ru') {
    const email = `${name.toLowerCase()}-${crypto.randomUUID().slice(0, 8)}@example.org`.replace(/[^\x20-\x7e]/g, 'x')
    await this.post('/api/auth/register', { email, password: 'orbit-journey-1', name, locale, timezone: 'Asia/Almaty' })
    return email
  }
  /** The semester of the samples, imported and planned, without the interface. */
  async semester() {
    const { readFileSync } = await import('node:fs')
    const parsed: Json[] = []
    for (const path of documents) {
      const file = { name: path.split('/').pop()!, mimeType: 'application/octet-stream', buffer: readFileSync(path) }
      parsed.push(...await this.call('POST', '/api/imports/parse', undefined, { multipart: { files: file } }))
    }
    await this.post('/api/imports/apply-all', { ids: parsed.map((x) => x.id) })
    await this.patch('/api/me/preferences', { onboarded: true })
    const plan = await this.post('/api/plan/propose', { trigger: 'manual' })
    await this.post(`/api/plan/proposals/${plan.id}/apply`)
  }
}

type Fixtures = { api: Api; at: (iso: string) => Promise<void>; problems: string[] }

export const test = base.extend<Fixtures>({
  api: async ({ page }, use) => { await use(new Api(page.context().request)) },
  /** Moves the clock of the browser and of the server for this journey. */
  at: async ({ page, api }, use) => {
    await use(async (iso) => {
      api.now = iso
      await page.context().clock.setFixedTime(new Date(iso))
      await page.context().setExtraHTTPHeaders({ 'X-Orbit-Now': iso })
    })
  },
  /** Nothing may fail quietly: errors in the console and answers with an error code end the journey. */
  problems: [async ({ page }, use) => {
    const found: string[] = []
    page.on('pageerror', (e) => found.push(e.message))
    // The browser itself reports every answer above 399, also the 401 that sends a visitor to the login page.
    page.on('console', (m) => { if (m.type() === 'error' && !m.text().startsWith('Failed to load resource')) found.push(m.text()) })
    page.on('response', (r) => { if (r.status() >= 500) found.push(`${r.status()} ${r.url()}`) })
    await use(found)
    expect(found).toEqual([])
  }, { auto: true }],
})

export const noSidewaysScroll = (page: Page) => expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - innerWidth), { message: 'the page must not scroll sideways' }).toBeLessThanOrEqual(0)
export const minutes = (a: string, b: string) => (Date.parse(b) - Date.parse(a)) / 60_000
