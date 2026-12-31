// Talking to an ORBIT server: finding it, signing in, and carrying a workspace from one place to another.

/** An error with a code that the interface can put into words (`errors` in frontend/src/i18n). */
export class Refusal extends Error {}

/** "orbit.example.com/plan" → "https://orbit.example.com". Passwords travel over HTTPS, or do not leave this computer at all. */
export function origin(text) {
  const typed = String(text).trim()
  let url
  try { url = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(typed) ? typed : `https://${typed}`) } catch { throw new Refusal('server_unreachable') }
  if (url.protocol === 'https:' || (url.protocol === 'http:' && ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname))) return url.origin
  throw new Refusal('address_not_secure')
}

/** One place where a workspace lives. `net` is the session of the window, so signing in here signs the window in. */
export class Place {
  constructor(net, base, agent) { this.net = net; this.base = base; this.agent = agent }

  async call(path, { method, json, body, timeout = 20_000 } = {}) {
    let answer
    try {
      answer = await this.net.fetch(this.base + path, {
        method: method ?? (json || body ? 'POST' : 'GET'), credentials: 'include', signal: AbortSignal.timeout(timeout), body: json ? JSON.stringify(json) : body,
        headers: { Origin: this.base, 'User-Agent': this.agent, ...(json && { 'Content-Type': 'application/json' }) },
      })
    } catch { throw new Refusal('server_unreachable') }
    if (answer.ok) return answer
    const said = await answer.json().catch(() => null)
    throw Object.assign(new Refusal(said?.error?.params?.reason === 'unsupported_version' ? 'unsupported_version' : said?.error?.code ?? 'not_orbit'), { status: answer.status })
  }

  /** What there is at this address. Asking for news without having signed in tells a current server from an older one. */
  async look() {
    const health = await (await this.call('/api/health')).json().catch(() => null)
    if (health?.status !== 'ok' || !health.version) throw new Refusal('not_orbit')
    const news = await this.call('/api/live').then(() => 401, (e) => e.status)
    if (news !== 401) throw new Refusal('server_too_old')
    const { first_run, signup } = await (await this.call('/api/setup')).json()
    return { address: this.base, first_run, signup }
  }
  async me() { return (await this.call('/api/me')).json() }
  signIn(email, password, code) { return this.call('/api/auth/login', { json: { email, password, code } }) }
  register(email, password, name, locale) { return this.call('/api/auth/register', { json: { email, password, name, locale, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone } }) }
  signOut() { return this.call('/api/auth/logout', { method: 'POST' }).catch(() => {}) }

  /** Everything as the archive that Settings → Data gives. */
  async pack() { return (await this.call('/api/portability/export', { timeout: 600_000 })).blob() }
  /** All or nothing: an archive with any problem changes nothing. */
  async unpack(archive, mode) {
    const body = new FormData()
    body.append('file', archive, 'orbit.zip')
    await this.call(`/api/portability/restore?mode=${mode}`, { body, timeout: 600_000 })
  }
}
