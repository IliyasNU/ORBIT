// ORBIT as a program: starts its own database and server, signs in by itself and shows the interface in a window.
import { spawn, spawnSync } from 'node:child_process'
import { createHash, randomBytes } from 'node:crypto'
import { appendFileSync, createWriteStream, existsSync, mkdirSync, readFileSync, readlinkSync, renameSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:net'
import { homedir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { app, BrowserWindow, dialog, Menu, nativeTheme, Notification, session, shell } from 'electron'

const here = dirname(fileURLToPath(import.meta.url))
const parts = app.isPackaged ? process.resourcesPath : join(here, 'build')
const win = process.platform === 'win32'
const russian = () => app.getLocale().startsWith('ru')

const home = process.env.ORBIT_HOME ?? (win ? join(process.env.LOCALAPPDATA ?? join(homedir(), 'AppData/Local'), 'ORBIT') : join(app.getPath('appData'), 'ORBIT'))
mkdirSync(home, { recursive: true })
app.setPath('userData', join(home, 'window'))
app.setAppUserModelId('app.orbit.desktop')
app.commandLine.appendSwitch('disable-component-update') // the program contacts nobody by itself
app.commandLine.appendSwitch('disable-blink-features', 'PushMessaging') // there is no push service here; see `remind`
app.userAgentFallback = app.userAgentFallback.replace(/ (orbit-desktop|ORBIT|Electron)\/\S+/g, '') + ' ORBIT-Desktop'

/**
 * PostgreSQL on Windows reads paths in the old alphabet of the system. "C:\\Users\\Әлия" is unreadable for it on most computers, so it gets a
 * link with a plain name to the same folder. Such links need no special rights.
 */
function plain(folder) {
  if (!win || /^[\x20-\x7e]*$/.test(folder)) return folder
  const place = join(process.env.PROGRAMDATA ?? 'C:\\ProgramData', 'ORBIT')
  mkdirSync(place, { recursive: true })
  const name = createHash('sha256').update(folder).digest('hex').slice(0, 12)
  const same = (link) => { try { return readlinkSync(link).replace(/[\\/]+$/, '').toLowerCase() === folder.toLowerCase() } catch { return false } }
  for (const link of [join(place, name), join(place, name + randomBytes(4).toString('hex'))]) {
    if (!same(link)) try { symlinkSync(folder, link, 'junction') } catch { continue }
    if (same(link)) return link
  }
  return folder
}
const homeOfDatabase = plain(home)
const cluster = join(homeOfDatabase, 'database')
const logs = join(home, 'logs')
const postgres = plain(join(parts, 'pgsql'))
const bin = (name) => join(postgres, 'bin', win ? `${name}.exe` : name)
const log = (text) => appendFileSync(join(logs, 'program.log'), `${new Date().toISOString()} ${text}\n`)

let window, server, base, databaseRuns = false, leaving = false
let remember = () => {} // the place and size of the window

// --- what belongs to this installation

/** Passwords nobody has to know: they protect the database and the account from other programs on this computer. */
function secrets() {
  const file = join(home, 'keys.json')
  if (existsSync(file)) return JSON.parse(readFileSync(file, 'utf8'))
  const made = { database: randomBytes(24).toString('hex'), account: randomBytes(24).toString('hex') }
  writeFileSync(file, JSON.stringify(made), { mode: 0o600 })
  return made
}

async function freePort(wanted) {
  const attempt = (port) => new Promise((resolve) => {
    const probe = createServer().once('error', () => resolve(null)).listen(port, '127.0.0.1', () => { const got = probe.address().port; probe.close(() => resolve(got)) })
  })
  return (await attempt(wanted)) ?? attempt(0)
}

// --- database

function tool(name, args) {
  return new Promise((resolve, reject) => {
    // A file and not a pipe: the database inherits it and would keep a pipe open for as long as it runs.
    const out = createWriteStream(join(logs, 'database-tools.log'), { flags: 'a' })
    out.once('open', () => spawn(bin(name), args, { cwd: homeOfDatabase, stdio: ['ignore', out, out], windowsHide: true })
      .once('error', reject).once('exit', (code) => { out.end(); code === 0 ? resolve() : reject(new Error(`${name}: ${code}`)) }))
  })
}

async function startDatabase(password) {
  if (!existsSync(join(cluster, 'PG_VERSION'))) {
    const fresh = `${cluster}.new` // an interrupted first start leaves nothing half made under the real name
    rmSync(fresh, { recursive: true, force: true })
    const file = join(homeOfDatabase, 'pw.tmp')
    writeFileSync(file, password, { mode: 0o600 })
    try {
      await tool('initdb', ['-D', fresh, '-U', 'orbit', '-A', 'scram-sha-256', `--pwfile=${file}`, '-E', 'UTF8', '--locale=C', '--locale-provider=builtin', '--builtin-locale=C.UTF-8'])
    } finally { rmSync(file, { force: true }) }
    appendFileSync(join(fresh, 'postgresql.conf'), "\nlisten_addresses = '127.0.0.1'\nunix_socket_directories = ''\nmax_connections = 40\n")
    renameSync(fresh, cluster)
  }
  // After a crash of the program the database may still be running, on a port nobody remembers.
  if (spawnSync(bin('pg_ctl'), ['status', '-D', cluster], { windowsHide: true }).status === 0) await tool('pg_ctl', ['stop', '-D', cluster, '-m', 'fast', '-w'])
  const port = await freePort(47831)
  await tool('pg_ctl', ['start', '-D', cluster, '-l', join(homeOfDatabase, 'logs', 'database.log'), '-o', `-p ${port}`, '-w', '-t', '120'])
  databaseRuns = true
  return port
}

// --- server

async function startServer(databasePort, password) {
  const port = await freePort(47830)
  base = `http://127.0.0.1:${port}`
  const out = createWriteStream(join(logs, 'server.log'))
  server = spawn(join(parts, 'python', win ? 'python.exe' : 'bin/python3'), ['-s', 'serve.py', String(port)], {
    cwd: join(parts, 'backend'), windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'],
    env: {
      ...process.env, PYTHONUTF8: '1', PYTHONDONTWRITEBYTECODE: '1', PYTHONHOME: undefined, PYTHONPATH: undefined, NO_PROXY: [process.env.NO_PROXY, '127.0.0.1'].filter(Boolean).join(','),
      ORBIT_DATABASE_URL: `postgresql+psycopg://orbit:${password}@127.0.0.1:${databasePort}/postgres`,
      ORBIT_DATA_DIR: join(home, 'data'), ORBIT_STATIC_DIR: join(parts, 'web'), ORBIT_PUBLIC_URL: base, ORBIT_SIGNUP: 'first', ORBIT_ENV: 'production',
    },
  })
  server.stdout.pipe(out)
  server.stderr.pipe(out)
  server.once('exit', (code) => { log(`server ended with ${code}`); server = null; if (!leaving) fail(new Error(`server: ${code}`)) })
  for (let i = 0; i < 600 && server; i++) {
    try { if ((await fetch(`${base}/api/health`)).ok) return } catch { /* not yet */ }
    await new Promise((r) => setTimeout(r, 200))
  }
  throw new Error('the server does not answer')
}

/** One person, one computer: the account is made and opened without asking. Returns the page to begin with. */
async function signIn(password) {
  const call = (path, body) => session.defaultSession.fetch(base + path, { method: body ? 'POST' : 'GET', credentials: 'include', headers: { 'Content-Type': 'application/json', Origin: base }, ...(body && { body: JSON.stringify(body) }) })
  if ((await call('/api/me')).ok) return '/'
  const email = 'me@orbit.local'
  if ((await (await call('/api/setup')).json()).first_run) {
    await call('/api/auth/register', { email, password, locale: 'ru', timezone: Intl.DateTimeFormat().resolvedOptions().timeZone })
    return '/welcome'
  }
  await call('/api/auth/login', { email, password }) // refused after the password was changed: then the sign-in page asks for it
  return '/'
}

// --- window

function open() {
  const file = join(home, 'window.json')
  let size = { width: 1360, height: 880 }
  try { size = { ...size, ...JSON.parse(readFileSync(file, 'utf8')) } } catch { /* the first time */ }
  window = new BrowserWindow({
    ...size, minWidth: 380, minHeight: 560, title: 'ORBIT', icon: join(here, 'icons/icon.png'), autoHideMenuBar: true,
    backgroundColor: nativeTheme.shouldUseDarkColors ? '#111216' : '#ffffff', webPreferences: { contextIsolation: true, sandbox: true, spellcheck: false },
  })
  if (size.maximized) window.maximize()
  remember = () => { try { writeFileSync(file, JSON.stringify({ ...window.getNormalBounds(), maximized: window.isMaximized(), zoom })) } catch { /* not important */ } }
  window.on('close', () => remember())
  // There is no menu here, so the usual keys for a larger or smaller page are answered by hand. The size is kept.
  let zoom = size.zoom ?? 0
  window.webContents.on('did-finish-load', () => window.webContents.setZoomLevel(zoom))
  window.webContents.on('before-input-event', (e, key) => {
    if (key.type !== 'keyDown' || key.alt || !(process.platform === 'darwin' ? key.meta : key.control)) return
    const step = ['=', '+'].includes(key.key) || ['Equal', 'NumpadAdd'].includes(key.code) ? 0.5 : ['-', '_'].includes(key.key) || ['Minus', 'NumpadSubtract'].includes(key.code) ? -0.5 : null
    if (step === null && !['Digit0', 'Numpad0'].includes(key.code)) return
    e.preventDefault()
    zoom = step === null ? 0 : Math.max(-2, Math.min(4, zoom + step))
    window.webContents.setZoomLevel(zoom)
  })
  window.on('page-title-updated', (e) => e.preventDefault())
  const outside = (url) => { if (/^(https?|mailto):/.test(url)) void shell.openExternal(url) }
  window.webContents.setWindowOpenHandler(({ url }) => { if (base && url.startsWith(`${base}/`)) return { action: 'allow', overrideBrowserWindowOptions: { autoHideMenuBar: true } }; outside(url); return { action: 'deny' } })
  window.webContents.on('will-navigate', (e, url) => { if (!base || !url.startsWith(`${base}/`)) { e.preventDefault(); outside(url) } })
  // Clearing the account ends on the sign-in page. Nobody knows a password here, so the program signs in again.
  let returning = false
  const back = async (_e, url) => {
    if (returning || leaving || !base || new URL(url).pathname !== '/login') return
    returning = true
    try {
      const page = await signIn(secrets().account)
      if ((await session.defaultSession.fetch(`${base}/api/me`, { credentials: 'include' })).ok) await window.loadURL(base + page)
    } catch (error) { log(`signing in again: ${error}`) }
    returning = false
  }
  window.webContents.on('did-navigate', back)
  window.webContents.on('did-navigate-in-page', back)
  void window.loadFile(join(here, 'splash.html'))
}

/** New messages of the bell also appear on the desktop while ORBIT is running. */
function remind() {
  const seen = new Set()
  const began = Date.now()
  setInterval(async () => {
    try {
      const answer = await session.defaultSession.fetch(`${base}/api/notifications?limit=20`, { credentials: 'include' })
      if (!answer.ok) return
      for (const n of (await answer.json()).items) {
        if (n.read_at || seen.has(n.id) || +new Date(n.deliver_at) < began) continue
        seen.add(n.id)
        const note = new Notification({ title: n.title, body: n.body })
        note.on('click', () => { if (!window) return; if (window.isMinimized()) window.restore(); window.focus(); void window.loadURL(base + (n.link || '/')) })
        note.show()
      }
    } catch { /* the next round will tell */ }
  }, 20_000)
}

// --- beginning and end

async function stop() {
  leaving = true
  if (server) {
    const gone = new Promise((r) => server.once('exit', r))
    server.stdin.end()
    const running = server
    const late = setTimeout(() => running.kill('SIGKILL'), 8000)
    await gone
    clearTimeout(late)
  }
  if (databaseRuns) await tool('pg_ctl', ['stop', '-D', cluster, '-m', 'fast', '-w']).catch((e) => log(String(e)))
  databaseRuns = false
}

async function fail(error) {
  if (leaving) return
  leaving = true
  log(`failed: ${error.stack ?? error}`)
  if (!process.env.ORBIT_QUIET) {
    const picked = dialog.showMessageBoxSync({
      type: 'error', title: 'ORBIT', message: russian() ? 'ORBIT не смог запуститься' : 'ORBIT could not start', detail: russian() ? `Ваши данные не тронуты. Подробности лежат в папке журналов.\n\n${error.message}` : `Your data is untouched. The log folder has the details.\n\n${error.message}`,
      buttons: russian() ? ['Закрыть', 'Открыть папку журналов'] : ['Close', 'Open the log folder'],
    })
    if (picked === 1) await shell.openPath(logs)
  }
  await stop()
  app.exit(1)
}

/** Only one ORBIT at a time. After a crash the system can go on for a while believing that the old one is open; then nobody is asked twice. */
async function alone() {
  const file = join(home, 'program.pid')
  const alive = () => { try { process.kill(Number(readFileSync(file, 'utf8')), 0); return true } catch { return false } }
  let free = app.requestSingleInstanceLock()
  if (!free && alive()) return false
  for (let i = 0; !free && i < 20; i++) {
    await new Promise((r) => setTimeout(r, 500))
    free = app.requestSingleInstanceLock()
  }
  if (!free) log('the lock of an earlier ORBIT is still there, going on without it')
  writeFileSync(file, String(process.pid))
  return true
}

mkdirSync(logs, { recursive: true })
process.on('uncaughtException', (error) => { log(`uncaught: ${error.stack ?? error}`); void fail(error) })
if (!await alone()) app.quit()
else {
  app.on('second-instance', () => { if (window) { if (window.isMinimized()) window.restore(); window.focus() } })
  app.on('window-all-closed', () => app.quit())
  app.on('before-quit', (e) => {
    // Leaving through the menu never closes the window by itself.
    if (window && !window.isDestroyed()) remember()
    if (server || databaseRuns) { e.preventDefault(); if (!leaving) void stop().then(() => app.exit(0)) }
  })
  void app.whenReady().then(async () => {
    Menu.setApplicationMenu(process.platform === 'darwin' ? Menu.buildFromTemplate([{ role: 'appMenu' }, { role: 'editMenu' }, { role: 'windowMenu' }]) : null)
    session.defaultSession.setPermissionRequestHandler((_w, what, answer) => answer(what === 'clipboard-sanitized-write' || what === 'fullscreen'))
    session.defaultSession.setSpellCheckerLanguages([]) // no dictionaries from the internet
    session.defaultSession.setSpellCheckerEnabled(false)
    open()
    try {
      const began = Date.now()
      const keys = secrets()
      const port = await startDatabase(keys.database)
      await startServer(port, keys.database)
      const page = await signIn(keys.account)
      if (leaving || !window || window.isDestroyed()) return
      await window.loadURL(base + page)
      remind()
      log(`ready after ${Date.now() - began} ms`)
    } catch (error) { await fail(error) }
  })
}
