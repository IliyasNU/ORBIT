import { ArrowUp, Check, CircleNotch, ClockCounterClockwise, NotePencil, Stop, Trash, X } from '@phosphor-icons/react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router'
import { data, http, type Schemas } from '@/api/client'
import { refreshWorkspace } from '@/api/imports'
import { refresh } from '@/app/query'
import { SidePanel } from '@/app/SidePanel'
import { ui } from '@/app/ui-state'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { Button, IconButton, Markdown, Menu, type MenuEntry, Skeleton, TextArea, toast } from '@/ui'
import { type Action, ask, type StreamEvent } from './stream'

type Detail = Schemas['ConversationDetail']
type Part = { type: 'text' | 'tool' | 'action'; text?: string; label?: string; id?: string; running?: boolean; action_id?: string | null }
type Message = { id: string; role: 'user' | 'assistant'; parts: Part[]; error?: string | null }

const LAST = 'orbit.conversation'

/** What the user is looking at, so that "this task" and "this course" mean something. */
function useView() {
  const { pathname } = useLocation()
  const [params] = useSearchParams()
  return useMemo(() => {
    const id = pathname.match(/^\/(courses|projects|roadmaps|p)\/([0-9a-f-]{36})/)
    const task_id = params.get('task')
    const kind = task_id ? 'task' : id?.[1] === 'courses' ? 'course' : id?.[1] === 'p' ? 'page' : id ? 'project' : pathname.startsWith('/plan') ? 'plan' : 'general'
    return {
      kind: kind as 'task' | 'course' | 'page' | 'project' | 'plan' | 'general',
      context: { route: pathname, date: params.get('date'), task_id, course_id: id?.[1] === 'courses' ? id[2] : null, project_id: id && id[1] !== 'courses' && id[1] !== 'p' ? id[2] : null, page_id: id?.[1] === 'p' ? id[2] : null },
    }
  }, [pathname, params])
}

export default function AssistantPanel() {
  const t = useT()
  const f = useFormat()
  const a = t.assistant
  const nav = useNavigate()
  const view = useView()
  const [id, setId] = useState<string | null>(() => localStorage.getItem(LAST))
  const [messages, setMessages] = useState<Message[]>([])
  const [actions, setActions] = useState<Record<string, Action>>({})
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const abort = useRef<AbortController | null>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const pinned = useRef(true)
  const { data: status } = useQuery({ queryKey: ['assistant-status'], queryFn: () => data(http.GET('/api/assistant/status')) })
  const { data: chats = [] } = useQuery({ queryKey: ['conversations'], queryFn: () => data(http.GET('/api/assistant/conversations')) })
  const { data: loaded, isError, isLoading } = useQuery({ queryKey: ['conversation', id], enabled: !!id && !messages.length, retry: false, staleTime: 0, queryFn: () => data(http.GET('/api/assistant/conversations/{conversation_id}', { params: { path: { conversation_id: id! } } })) })

  const show = useCallback((d: Detail) => {
    setMessages(d.messages.map((m) => ({ id: m.id, role: m.role, error: m.error, parts: m.parts.map((p) => ({ type: p.type, text: p.text, label: p.label, action_id: p.action_id })) })))
    setActions(Object.fromEntries(d.actions.map((x) => [x.id, x])))
  }, [])
  // biome-ignore lint: only a freshly loaded conversation replaces what is on screen
  useEffect(() => { if (loaded && !messages.length && loaded.id === id) show(loaded) }, [loaded])
  useEffect(() => { if (isError) { localStorage.removeItem(LAST); setId(null) } }, [isError])
  useEffect(() => { if (!matchMedia('(hover: none)').matches) input.current?.focus(); return () => abort.current?.abort() }, [])
  // biome-ignore lint: follow the answer while the reader is at the end
  useEffect(() => { const el = scroller.current; if (el && pinned.current) el.scrollTop = el.scrollHeight }, [messages, actions])

  const open = (next: string | null) => {
    abort.current?.abort()
    if (next) localStorage.setItem(LAST, next)
    else localStorage.removeItem(LAST)
    setMessages([])
    setActions({})
    setId(next)
    pinned.current = true
    input.current?.focus()
  }

  const onEvent = (e: StreamEvent) => {
    if (e.type === 'action') setActions((old) => ({ ...old, [e.action.id]: e.action }))
    setMessages((old) => {
      const last = old.at(-1)
      if (!last || last.role !== 'assistant') return old
      let parts = last.parts
      let error = last.error
      if (e.type === 'text') {
        const tail = parts.at(-1)
        parts = tail?.type === 'text' ? [...parts.slice(0, -1), { ...tail, text: (tail.text ?? '') + e.delta }] : [...parts, { type: 'text', text: e.delta }]
      } else if (e.type === 'tool') {
        const known = parts.findIndex((p) => p.type === 'tool' && p.id === e.id)
        const part: Part = { type: 'tool', id: e.id, label: e.label, running: e.state === 'running' }
        parts = known >= 0 ? parts.map((p, i) => (i === known ? part : p)) : [...parts, part]
      } else if (e.type === 'action') parts = [...parts, { type: 'action', action_id: e.action.id }]
      else if (e.type === 'error') error = e.code
      return [...old.slice(0, -1), { ...last, parts, error }]
    })
    if (e.type === 'action' && e.action.status === 'applied') void refreshWorkspace()
  }

  const send = async (value: string) => {
    const question = value.trim()
    if (!question || busy) return
    setText('')
    setBusy(true)
    pinned.current = true
    setMessages((old) => [...old, { id: `u${old.length}`, role: 'user', parts: [{ type: 'text', text: question }] }, { id: `a${old.length}`, role: 'assistant', parts: [] }])
    const control = new AbortController()
    abort.current = control
    try {
      let chat = id
      if (!chat) {
        chat = (await data(http.POST('/api/assistant/conversations', { body: { title: '' } }))).id
        localStorage.setItem(LAST, chat)
        setId(chat)
      }
      await ask(chat, { text: question, context: view.context }, onEvent, control.signal)
    } catch (error) {
      if (control.signal.aborted) onEvent({ type: 'error', code: 'stopped' })
      else { toast.error(error); setMessages((old) => (old.at(-1)?.parts.length ? old : old.slice(0, -2))); setText(question) }
    } finally {
      setBusy(false)
      void refresh('conversations')
    }
  }

  const waiting = Object.values(actions).filter((x) => x.status === 'pending')
  const update = (rows: Action[]) => { setActions((old) => ({ ...old, ...Object.fromEntries(rows.map((x) => [x.id, x])) })); void refreshWorkspace(); void refresh('conversations', 'draft') }
  const decide = useMutation({
    mutationFn: async ({ ids, what }: { ids: string[]; what: 'approve' | 'reject' | 'undo' }) => {
      if (what === 'approve' && ids.length > 1) return (await data(http.POST('/api/assistant/actions/approve', { body: { ids } }))).actions
      const params = { params: { path: { action_id: ids[0]! } } }
      return [await data(what === 'approve' ? http.POST('/api/assistant/actions/{action_id}/approve', params) : what === 'reject' ? http.POST('/api/assistant/actions/{action_id}/reject', params) : http.POST('/api/assistant/actions/{action_id}/undo', params))]
    },
    onSuccess: update,
  })
  const history: MenuEntry[] = chats.length ? [...chats.slice(0, 20).map((c): MenuEntry => ({ type: 'check', label: c.title || a.newChat, checked: c.id === id, onSelect: () => open(c.id) })), ...(id ? [{ type: 'separator' } as MenuEntry, { icon: Trash, label: a.deleteChat, danger: true, onSelect: () => { const gone = id; open(null); void data(http.DELETE('/api/assistant/conversations/{conversation_id}', { params: { path: { conversation_id: gone } } })).then(() => refresh('conversations'), toast.error) } } as MenuEntry] : [])] : [{ type: 'label', label: a.noHistory }]
  const close = useCallback(() => ui().set({ assistant: false }), [])

  return (
    <SidePanel title={a.title} onClose={close}>
      <div className="flex h-13 shrink-0 items-center gap-1 pl-5 pr-3">
        <h2 className="flex-1 text-section">{a.title}</h2>
        <Menu items={history}><IconButton icon={ClockCounterClockwise} label={a.history} /></Menu>
        <IconButton icon={NotePencil} label={a.newChat} onClick={() => open(null)} />
        <IconButton icon={X} label={t.common.close} shortcut="mod+j" onClick={close} />
      </div>
      <div ref={scroller} onScroll={(e) => { const el = e.currentTarget; pinned.current = el.scrollHeight - el.scrollTop - el.clientHeight < 60 }} className="scroll-area flex min-h-0 flex-1 flex-col px-5 pb-4">
        {isLoading && !messages.length ? <div className="space-y-3 pt-2"><Skeleton className="ml-auto h-8 w-2/3" /><Skeleton className="h-4 w-full" /><Skeleton className="h-4 w-4/5" /></div> : !messages.length ? (
          <div className="mt-auto pb-2">
            <p className="mb-3 text-title">{a.hello}</p>
            {a.ideas[view.kind].map((idea) => <button key={idea} type="button" onClick={() => void send(idea)} className="-mx-2.5 flex min-h-9 w-[calc(100%+20px)] items-center rounded-lg px-2.5 text-left text-ink-2 transition-colors hover:bg-hover hover:text-ink touch:min-h-11">{idea}</button>)}
          </div>
        ) : (
          <div className="mt-auto flex flex-col gap-4 pt-3">
            {messages.map((m, i) => m.role === 'user' ? (
              <div key={m.id} className="ml-10 self-end whitespace-pre-wrap rounded-xl bg-active px-3.5 py-2 [overflow-wrap:anywhere]">{m.parts.map((p) => p.text).join('')}</div>
            ) : (
              <div key={m.id} className="flex flex-col gap-2" aria-live={i === messages.length - 1 ? 'polite' : undefined}>
                {m.parts.map((p, k) => {
                  if (p.type === 'text') return <Markdown key={k} text={p.text ?? ''} />
                  if (p.type === 'tool') return <div key={k} className="flex items-center gap-2 text-sm text-ink-3">{p.running ? <CircleNotch size={13} className="animate-spin" /> : <Check size={13} />}{p.label}</div>
                  const x = p.action_id ? actions[p.action_id] : undefined
                  return x && <ActionView key={k} action={x} busy={decide.isPending} onDecide={(what) => decide.mutate({ ids: [x.id], what })} />
                })}
                {busy && i === messages.length - 1 && !m.parts.length && <div className="flex items-center gap-2 text-ink-3"><span className="size-2 animate-[pulse-soft_1.4s_ease-in-out_infinite] rounded-full bg-sun" />{a.thinking}</div>}
                {m.error && <p className="text-sm text-ink-3">{m.error === 'stopped' ? a.stopped : ((t.errors as Record<string, string>)[m.error] ?? t.errors.unknown)}</p>}
              </div>
            ))}
            {waiting.length > 1 && <Button variant="primary" size="sm" className="self-start" busy={decide.isPending} onClick={() => decide.mutate({ ids: waiting.map((x) => x.id), what: 'approve' })}>{a.acceptAll(waiting.length)}</Button>}
          </div>
        )}
      </div>
      <form className="shrink-0 px-4 pb-4 pb-safe" onSubmit={(e) => { e.preventDefault(); void send(text) }}>
        <div className="flex items-end gap-2 rounded-xl py-1.5 pl-3.5 pr-1.5 shadow-[inset_0_0_0_1px_var(--line-strong)] transition-shadow focus-within:shadow-[inset_0_0_0_1.5px_var(--ink)]">
          <TextArea ref={input} plain value={text} rows={1} maxRows={8} placeholder={a.placeholder} aria-label={a.placeholder} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void send(text) } }} className="flex-1 py-1.5" />
          {busy ? <IconButton icon={Stop} weight="fill" label={a.stop} tooltipSide="top" onClick={() => abort.current?.abort()} className="bg-ink text-inverse hover:bg-ink hover:text-inverse" /> : <IconButton type="submit" icon={ArrowUp} weight="bold" label={a.send} tooltipSide="top" disabled={!text.trim()} className="bg-ink text-inverse hover:bg-ink hover:text-inverse hover:opacity-85" />}
        </div>
        {status && status.mode !== 'ai' && <p className="mt-2 flex justify-between gap-3 px-1 text-sm text-ink-3"><span>{status.problem ? a.problem : a.builtin}</span>{status.configurable && <Link to="/settings/assistant" onClick={() => nav('/settings/assistant')} className="shrink-0 hover:text-ink">{a.connect}</Link>}</p>}
        {status?.mode === 'ai' && chats.some((c) => c.id !== id && c.pending) && <p className="mt-2 px-1 text-sm text-ink-3">{a.pending(chats.reduce((s, c) => s + (c.id !== id ? (c.pending ?? 0) : 0), 0))} · {f.number(chats.filter((c) => c.pending).length)}</p>}
      </form>
    </SidePanel>
  )
}

/** A proposed change: dashed while it waits, a quiet line once decided. */
function ActionView({ action: x, busy, onDecide }: { action: Action; busy: boolean; onDecide: (what: 'approve' | 'reject' | 'undo') => void }) {
  const t = useT()
  const a = t.assistant
  const pending = x.status === 'pending'
  const items = x.result?.items ?? []
  const link = items.length === 1 ? itemLink(items[0]!.type, items[0]!.id) : null
  const name = items.length === 1 && items[0]!.title ? items[0]!.title : x.preview.title
  if (!pending) {
    const word = { applied: a.applied, rejected: a.rejected, undone: a.undone, failed: a.failed }[x.status as 'applied']
    return (
      <div className="flex min-h-8 items-center gap-2.5 border-l-2 border-line-strong pl-3 text-ink-2">
        <span className="min-w-0 flex-1"><span className={cx(x.status !== 'applied' && 'text-ink-3')}>{link && x.status === 'applied' ? <Link to={link} className="text-ink hover:underline">{name}</Link> : x.preview.title}</span><span className="ml-2 text-sm text-ink-3">{word}{x.status === 'failed' && x.error && `: ${(t.errors as Record<string, string>)[x.error] ?? t.errors.unknown}`}</span></span>
        {x.status === 'applied' && x.undoable && <Button size="sm" variant="ghost" disabled={busy} onClick={() => onDecide('undo')}>{t.common.undo}</Button>}
      </div>
    )
  }
  return (
    <div className="page-in rounded-xl border-[1.5px] border-dashed border-line-strong p-3.5">
      <div className={cx('font-medium', x.preview.danger && 'text-danger')}>{x.preview.title}</div>
      {!!x.preview.lines?.length && <ul className="mt-1 max-h-60 overflow-y-auto text-sm text-ink-2">{x.preview.lines.map((l, i) => <li key={i} className="py-px">{l}</li>)}</ul>}
      <div className="mt-3 flex gap-1.5"><Button size="sm" variant={x.preview.danger ? 'danger' : 'primary'} disabled={busy} onClick={() => onDecide('approve')}>{a.accept}</Button><Button size="sm" variant="ghost" disabled={busy} onClick={() => onDecide('reject')}>{a.reject}</Button></div>
    </div>
  )
}

function itemLink(type: string, id: string): string | null {
  const paths: Record<string, string> = { task: `/tasks/${id}`, course: `/courses/${id}`, project: `/projects/${id}`, roadmap: `/roadmaps/${id}`, page: `/p/${id}`, goal: `/goals?goal=${id}`, habit: `/goals?habit=${id}`, event: '/plan', block: '/plan' }
  return paths[type] ?? null
}
