import createClient, { type Middleware } from 'openapi-fetch'
import { network } from '@/lib/network'
import type { components, paths } from './schema'

export type Schemas = components['schemas']

/** Error with a stable code from the server; the interface translates codes, never raw messages. */
export class ApiError extends Error {
  constructor(
    readonly code: string,
    readonly status: number,
    readonly params: Record<string, unknown> = {},
  ) {
    super(code)
    this.name = 'ApiError'
  }
}

/** The name of this window. The server sends it along with news, so that a window does not load its own changes again. */
export const CLIENT = Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, '0')).join('')

const problems: Middleware = {
  async onResponse({ response }) {
    const saved = response.headers.get('x-orbit-saved')
    if (saved === null) network.reached()
    else network.lost(saved)
    if (response.ok) return
    let code = response.status >= 500 ? 'server' : 'unknown'
    let params: Record<string, unknown> = {}
    try {
      const body = (await response.clone().json()) as { error?: { code: string; params?: Record<string, unknown> } }
      if (body.error) {
        code = body.error.code
        params = body.error.params ?? {}
      }
    } catch {
      // Not JSON: a proxy or the network answered instead of the application.
    }
    if (response.status === 401 && code === 'unauthenticated') window.dispatchEvent(new Event('orbit:signed-out'))
    throw new ApiError(code, response.status, params)
  },
  onError() {
    network.lost()
    return new ApiError('network', 0)
  },
}

export const http = createClient<paths>({ baseUrl: '/', headers: { 'X-Orbit-Client': CLIENT } })
http.use(problems)

/** Unwraps an openapi-fetch result: errors were already thrown by the middleware. */
export async function data<T>(request: Promise<{ data?: T }>): Promise<T> {
  const result = await request
  return result.data as T
}
