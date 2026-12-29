// Collects everything the program carries inside: the interface, the server with its own Python, and PostgreSQL.
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { cpSync, existsSync, lstatSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const POSTGRES = '17.12.0-beta.19' // of the package; the server inside is the stable 17
const PYTHON = '3.13'

const here = dirname(fileURLToPath(import.meta.url))
const root = join(here, '..')
const out = join(here, 'build')
const win = process.platform === 'win32'
const arch = process.env.ORBIT_ARCH ?? process.arch
const run = (cmd, args, opts = {}) => execFileSync(cmd, args, { stdio: ['ignore', 'pipe', 'inherit'], cwd: root, shell: win && cmd === 'npm', encoding: 'utf8', maxBuffer: 1 << 28, ...opts })
const files = (dir) => readdirSync(dir, { recursive: true, withFileTypes: true }).filter((x) => !x.isDirectory()).map((x) => join(x.parentPath, x.name))

rmSync(out, { recursive: true, force: true })
mkdirSync(out)

console.log('interface')
if (!existsSync(join(root, 'frontend/node_modules'))) run('npm', ['ci', '--no-audit', '--no-fund'], { cwd: join(root, 'frontend') })
run('npm', ['exec', 'vite', 'build'], { cwd: join(root, 'frontend') })
cpSync(join(root, 'frontend/dist'), join(out, 'web'), { recursive: true })

console.log('server')
const clean = { recursive: true, filter: (x) => basename(x) !== '__pycache__' }
for (const x of ['orbit', 'migrations', 'alembic.ini']) cpSync(join(root, 'backend', x), join(out, 'backend', x), clean)
cpSync(join(here, 'serve.py'), join(out, 'backend/serve.py'))
cpSync(join(root, 'samples'), join(out, 'samples'), clean)

console.log('python')
const work = mkdtempSync(join(tmpdir(), 'orbit-'))
run('uv', ['python', 'install', PYTHON, '--install-dir', join(work, 'py'), '--no-bin'])
const made = readdirSync(join(work, 'py')).find((x) => x.startsWith('cpython-') && !lstatSync(join(work, 'py', x)).isSymbolicLink())
cpSync(join(work, 'py', made), join(out, 'python'), { recursive: true, verbatimSymlinks: true })
const python = join(out, 'python', win ? 'python.exe' : 'bin/python3')
writeFileSync(join(work, 'req.txt'), run('uv', ['export', '--frozen', '--no-dev', '--no-emit-project', '--no-hashes'], { cwd: join(root, 'backend') }))
run('uv', ['pip', 'install', '--python', python, '--break-system-packages', '--link-mode', 'copy', '-r', join(work, 'req.txt')])
const lib = join(out, 'python', win ? 'Lib' : `lib/python${PYTHON}`)
for (const x of ['test', 'idlelib', 'tkinter', 'turtledemo', 'ensurepip', 'site-packages/pip']) rmSync(join(lib, x), { recursive: true, force: true })
for (const x of ['include', 'share', 'tcl', 'libs', 'lib/tcl9.0', 'lib/tk9.0', 'lib/tcl8.6', 'lib/tk8.6']) rmSync(join(out, 'python', x), { recursive: true, force: true })
// Compiled once here, because the folder of an installed program is not written to.
run(python, ['-m', 'compileall', '-q', '-j', '0', '--invalidation-mode', 'unchecked-hash', lib, join(out, 'backend')])

console.log('postgresql')
const name = `@embedded-postgres/${win ? 'windows' : process.platform}-${arch}`
run('npm', ['pack', '-s', `${name}@${POSTGRES}`], { cwd: work })
run('tar', ['xzf', readdirSync(work).find((x) => x.endsWith('.tgz'))], { cwd: work })
const native = join(work, 'package/native')
for (const { source, target } of JSON.parse(readFileSync(join(native, 'pg-symlinks.json'), 'utf8'))) {
  const to = join(work, 'package', target)
  if (existsSync(to)) unlinkSync(to)
  if (win) cpSync(join(work, 'package', source), to)
  else symlinkSync(basename(source), to)
}
rmSync(join(native, 'pg-symlinks.json'))
for (const x of files(native)) if (/\.(lib|a)$|[\\/]wx[^\\/]*\.dll$|testplug\.dll$|[\\/](doc|man)[\\/]/.test(x)) unlinkSync(x)
if (!win) {
  // The same library under several names is kept once.
  const seen = new Map()
  for (const x of files(join(native, 'lib')).sort((a, b) => b.length - a.length)) {
    if (lstatSync(x).isSymbolicLink()) continue
    const id = dirname(x) + createHash('sha256').update(readFileSync(x)).digest('hex')
    if (seen.has(id)) { unlinkSync(x); symlinkSync(basename(seen.get(id)), x) } else seen.set(id, x)
  }
}
cpSync(native, join(out, 'pgsql'), { recursive: true, verbatimSymlinks: true })
rmSync(work, { recursive: true, force: true })
console.log('ready:', out)
