// Runs the program itself:   node smoke.mjs [path of the executable]
// First start, a real document, closing, starting again, a crash, and nothing left running.
import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { _electron } from 'playwright-core'

const here = dirname(fileURLToPath(import.meta.url))
const executablePath = process.argv[2]
const home = process.env.ORBIT_HOME ?? join(mkdtempSync(join(tmpdir(), 'orbit ')), 'Әлия')
const shots = process.env.ORBIT_SHOTS ?? join(here, 'shots')
mkdirSync(shots, { recursive: true })
let failed = 0
const ok = (what, value, more = '') => { if (!value) failed++; console.log(value ? '  ok ' : 'FAIL ', what, more) }

async function start() {
  const began = Date.now()
  const args = [...(executablePath ? [] : [here]), ...(process.platform === 'linux' ? ['--no-sandbox'] : [])]
  const app = await _electron.launch({ executablePath, args, env: { ...process.env, ORBIT_HOME: home, ORBIT_QUIET: '1' }, timeout: 60_000 })
  const page = await app.firstWindow()
  await page.waitForURL(/^http:\/\/127\.0\.0\.1/, { timeout: 180_000 })
  await page.waitForLoadState('networkidle')
  return { app, page, took: Date.now() - began }
}
const api = (page, method, path, body) => page.evaluate(async ([m, p, b]) => {
  const r = await fetch(p, { method: m, headers: b ? { 'Content-Type': 'application/json' } : {}, body: b && JSON.stringify(b) })
  return { status: r.status, body: await r.json().catch(() => null) }
}, [method, path, body])

try {
  let { app, page, took } = await start()
  ok('the first start leads to the welcome page', page.url().endsWith('/welcome'), `${took} ms ${page.url()}`)
  await page.screenshot({ path: join(shots, '1-welcome.png') })
  ok('the parts of the server are its own', (await app.evaluate(({ app }) => app.getPath('userData'))).startsWith(home))
  const pdf = readFileSync(join(here, '../samples/syllabus-physics.pdf')).toString('base64')
  const read = await page.evaluate(async (b64) => {
    const form = new FormData()
    form.append('files', new File([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], 'Физика.pdf', { type: 'application/pdf' }))
    const r = await fetch('/api/imports/parse', { method: 'POST', body: form })
    return { status: r.status, body: await r.json() }
  }, pdf)
  ok('a PDF is read', read.body[0]?.draft?.items?.length > 5, `${read.status} ${read.body[0]?.draft?.items?.length}`)
  ok('the sample semester loads', (await api(page, 'POST', '/api/imports/sample')).status === 201)
  const found = await api(page, 'GET', `/api/search?q=${encodeURIComponent('ЛАБОРАТОРНАЯ')}`)
  ok('search ignores case in Russian', JSON.stringify(found.body).includes('Лабораторная'))
  const base = new URL(page.url()).origin
  await api(page, 'PATCH', '/api/me', { name: 'Алия' })
  await page.reload()
  await page.getByRole('button', { name: 'Пропустить настройку' }).click()
  await page.waitForTimeout(1500)
  await page.screenshot({ path: join(shots, '2-today.png') })
  await page.goto(`${base}/plan`)
  await page.waitForTimeout(1500)
  await page.screenshot({ path: join(shots, '3-plan.png') })
  await api(page, 'POST', '/api/auth/logout')
  await page.goto(`${base}/login`)
  await page.waitForURL(`${base}/`, { timeout: 15_000 }).catch(() => {})
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(1000)
  ok('it never asks for a password', page.url() === `${base}/`, page.url())
  const zoom = () => app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].webContents.getZoomFactor())
  await app.evaluate(({ BrowserWindow }, modifier) => BrowserWindow.getAllWindows()[0].webContents.sendInputEvent({ type: 'keyDown', keyCode: '=', modifiers: [modifier] }), process.platform === 'darwin' ? 'meta' : 'control')
  await page.waitForTimeout(500)
  const larger = await zoom()
  ok('the page can be made larger', larger > 1, larger)
  const tasks = (await api(page, 'GET', '/api/tasks?status=all')).body.length
  await app.close()

  ;({ app, page, took } = await start())
  ok('the second start opens at once, without signing in', !/welcome|login/.test(page.url()), `${took} ms ${page.url()}`)
  ok('the size is kept', Math.abs((await zoom()) - larger) < 0.01, await zoom())
  ok('everything is still there', (await api(page, 'GET', '/api/tasks?status=all')).body.length === tasks && tasks > 100, `${tasks} tasks`)
  const pid = Number(readFileSync(join(home, 'program.pid'), 'utf8'))
  process.kill(pid, 'SIGKILL') // the program dies, its database goes on
  await new Promise((r) => setTimeout(r, 3000))

  ;({ app, page, took } = await start())
  ok('it starts after a crash', (await api(page, 'GET', '/api/tasks?status=all')).body?.length === tasks, `${took} ms`)
  await app.close()
  await new Promise((r) => setTimeout(r, 1500))
  ok('the database is closed', !existsSync(join(home, 'database/postmaster.pid')))
  const list = process.platform === 'win32' ? spawnSync('tasklist', { encoding: 'utf8' }).stdout : spawnSync('ps', ['-eo', 'args'], { encoding: 'utf8' }).stdout
  ok('nothing is left running', !list.split('\n').some((x) => /serve\.py|pgsql/.test(x)))
} catch (error) { failed++; console.log('STOP', error.message.split('\n').slice(0, 6).join('\n')) }
if (failed && existsSync(join(home, 'logs'))) for (const f of readdirSync(join(home, 'logs'))) console.log(`--- ${f}\n${readFileSync(join(home, 'logs', f), 'utf8').slice(-2500)}`)
process.exit(failed ? 1 : 0)
