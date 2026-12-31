import { ApiError, CLIENT } from '@/api/client'
import type { Schemas } from '@/api/client'

export type Action = Schemas['ActionOut']
export type StreamEvent =
  | { type: 'text'; delta: string }
  | { type: 'tool'; id: string; name: string; label: string; state: 'running' | 'done' }
  | { type: 'action'; action: Action }
  | { type: 'error'; code: string }
  | { type: 'done'; message_id: string }

/** Reads the answer as it is written. Aborting the signal stops it on the server too. */
export async function ask(conversation: string, body: object, onEvent: (e: StreamEvent) => void, signal: AbortSignal) {
  const response = await fetch(`/api/assistant/conversations/${conversation}/messages`, {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Orbit-Client': CLIENT }, body: JSON.stringify(body), signal,
  })
  if (!response.ok || !response.body) {
    const problem = (await response.json().catch(() => null)) as { error?: { code: string } } | null
    throw new ApiError(problem?.error?.code ?? 'server', response.status)
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) return
    buffer += value
    let cut = buffer.indexOf('\n\n')
    for (; cut >= 0; cut = buffer.indexOf('\n\n')) {
      const data = buffer.slice(0, cut).split('\n').filter((l) => l.startsWith('data:')).map((l) => l.slice(5).trimStart()).join('\n')
      buffer = buffer.slice(cut + 2)
      if (data) onEvent(JSON.parse(data) as StreamEvent)
    }
  }
}
