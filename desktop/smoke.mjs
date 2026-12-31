// Runs the program itself:   node smoke.mjs [path of the executable]
// First start, a real document, closing, starting again, a crash, nothing left running; then the same workspace on a server.
import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { _electron } from 'playwright-core'

const here = dirname(fileURLToPath(import.meta.url))
const executablePath = process.argv[2]
const own = process.env.ORBIT_HOME ?? join(mkdtempSync(join(tmpdir(), 'orbit ')), 'Әлия')
const shots = process.env.ORBIT_SHOTS ?? join(here, 'shots')
mkdirSync(shots, { recursive: true })
let failed = 0
const ok = (what, value, more = '') => { if (!value) failed++; console.log(value ? '  ok ' : 'FAIL ', what, more) }

async function start(home = own) {
  const began = Date.now()
  const args = [...(executablePath ? [] : [here]), ...(process.platform === 'linux' ? ['--no-sandbox'] : [])]
  const app = await _electron.launch({ executablePath, args, env: { ...process.env, ORBIT_HOME: home, ORBIT_QUIET: '1' }, timeout: 60_000 })
  const page = await app.firstWindow()
  await page.waitForURL(/^http:\/\/127\.0\.0\.1/, { timeout: 180_000 })
  await page.waitForLoadState('load')
  await page.locator('main, form, h1').first().waitFor()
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
  ok('the parts of the server are its own', (await app.evaluate(({ app }) => app.getPath('userData'))).startsWith(own))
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
  await page.waitForTimeout(2000)
  ok('it never asks for a password', page.url() === `${base}/`, page.url())
  const tasks = (await api(page, 'GET', '/api/tasks?status=all')).body.length
  await app.close()

  ;({ app, page, took } = await start())
  ok('the second start opens at once, without signing in', !/welcome|login/.test(page.url()), `${took} ms ${page.url()}`)
  ok('everything is still there', (await api(page, 'GET', '/api/tasks?status=all')).body.length === tasks && tasks > 100, `${tasks} tasks`)
  const pid = Number(readFileSync(join(own, 'program.pid'), 'utf8'))
  process.kill(pid, 'SIGKILL') // the program dies, its database goes on
  await new Promise((r) => setTimeout(r, 3000))

  ;({ app, page, took } = await start())
  ok('it starts after a crash', (await api(page, 'GET', '/api/tasks?status=all')).body?.length === tasks, `${took} ms`)
  await app.close()
  await new Promise((r) => setTimeout(r, 1500))
  ok('the database is closed', !existsSync(join(own, 'database/postmaster.pid')))
  const list = process.platform === 'win32' ? spawnSync('tasklist', { encoding: 'utf8' }).stdout : spawnSync('ps', ['-eo', 'args'], { encoding: 'utf8' }).stdout
  ok('nothing is left running', !list.split('\n').some((x) => /serve\.py|pgsql/.test(x)))

  // A second ORBIT on this computer plays the server. Its account has a password that only its folder knows.
  const elsewhere = mkdtempSync(join(tmpdir(), 'orbit-server-'))
  const other = await start(elsewhere)
  const address = new URL(other.page.url()).origin
  await other.page.getByRole('button', { name: 'Пропустить настройку' }).click()
  await other.page.waitForURL(`${address}/`)
  await api(other.page, 'POST', '/api/tasks', { title: 'С телефона' })
  const { account } = JSON.parse(readFileSync(join(elsewhere, 'keys.json'), 'utf8'))
  const titles = async (page) => (await api(page, 'GET', '/api/tasks?status=all')).body.map((x) => x.title)

  ;({ app, page } = await start())
  await page.goto(`${new URL(page.url()).origin}/settings/sync`)
  await page.getByRole('button', { name: 'Подключить' }).click()
  const form = page.getByRole('dialog')
  await form.getByLabel('Адрес ORBIT').fill('http://example.com')
  await form.getByRole('button', { name: 'Дальше' }).click()
  await form.getByText('Нужен адрес, который начинается с https://').waitFor()
  await form.getByLabel('Адрес ORBIT').fill(address)
  await form.getByRole('button', { name: 'Дальше' }).click()
  await form.getByLabel('Почта').fill('me@orbit.local')
  await form.getByLabel('Пароль').fill('wrong')
  await form.getByRole('button', { name: 'Подключить' }).click()
  await form.getByText('Неверная почта или пароль').waitFor()
  ok('a wrong password changes nothing', (await api(page, 'GET', '/api/tasks?status=all')).body.length === tasks)
  await page.screenshot({ path: join(shots, '4-connect.png') })
  await form.getByLabel('Пароль').fill(account)
  await form.getByRole('button', { name: 'Подключить' }).click()
  await page.waitForURL(`${address}/`, { timeout: 60_000 })
  const together = await titles(page)
  ok('the data of the computer joins that of the server', together.length === tasks + 1 && together.includes('С телефона'), `${together.length}`)
  await page.goto(`${address}/settings/sync`)
  await page.getByText('Работает', { exact: true }).waitFor({ timeout: 15_000 })
  await page.screenshot({ path: join(shots, '5-connected.png') })
  await page.goto(`${address}/settings/profile`)
  ok('connected, it shows the account', await page.getByText('me@orbit.local').waitFor({ timeout: 10_000 }).then(() => true, () => false))
  await page.goto(`${address}/tasks`)
  await api(other.page, 'POST', '/api/tasks', { title: 'Появляется сама', due_date: new Date().toISOString().slice(0, 10) })
  await page.getByText('Появляется сама').first().waitFor({ timeout: 10_000 }).then(() => ok('a change elsewhere appears by itself', true), () => ok('a change elsewhere appears by itself', false))
  await page.waitForTimeout(1500)
  ok('its own database rests meanwhile', !existsSync(join(own, 'database/postmaster.pid')))
  await app.close()

  ;({ app, page, took } = await start())
  ok('it stays connected', page.url().startsWith(address) && !page.url().includes('login') && (await titles(page)).includes('Появляется сама'), `${took} ms ${page.url()}`)
  await page.goto(`${address}/settings/sync`)
  await page.getByRole('button', { name: 'Отключить' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Отключить' }).click()
  await page.waitForURL((url) => url.origin !== address, { timeout: 60_000 })
  await page.waitForLoadState('load')
  ok('everything comes back to the computer', (await titles(page)).includes('Появляется сама') && (await titles(page)).length === tasks + 2)
  ok('a copy of the earlier data is kept', readdirSync(join(own, 'copies')).length === 1)
  await app.close()
  await other.app.close()
} catch (error) { failed++; console.log('STOP', error.message.split('\n').slice(0, 6).join('\n')) }
if (failed && existsSync(join(own, 'logs'))) for (const f of readdirSync(join(own, 'logs'))) console.log(`--- ${f}\n${readFileSync(join(own, 'logs', f), 'utf8').slice(-2500)}`)
process.exit(failed ? 1 : 0)
