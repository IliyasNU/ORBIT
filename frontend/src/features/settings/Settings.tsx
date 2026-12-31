import {
  ArrowClockwise, Bell, CalendarDots, CaretLeft, CaretRight, Copy, Devices, DownloadSimple, HardDrives, type Icon, Plus, SignOut, Sparkle, Stack, Trash, UploadSimple, User as UserIcon, Waves, X,
} from '@phosphor-icons/react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { type ReactNode, useEffect, useRef, useState } from 'react'
import { NavLink, useNavigate, useParams } from 'react-router'
import { data, http, type Schemas } from '@/api/client'
import { refreshWorkspace } from '@/api/imports'
import type { Preferences, User } from '@/api/types'
import { Page, PageTitle } from '@/app/Page'
import { queryClient, refresh } from '@/app/query'
import { openApp, savePrefs, signOut, useAreas, useMe, usePrefs } from '@/app/session'
import { keys } from '@/api/keys'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isDesktop, isLocal, program } from '@/lib/desktop'
import { network } from '@/lib/network'
import { useFormat } from '@/lib/format'
import { disablePush, enablePush, pushState } from '@/lib/push'
import {
  Button, Combo, Confirm, Dialog, Field, Glyph, IconButton, IconPicker, Input, Segmented, Select, Switch, TimeField, toast, useCompact,
} from '@/ui'
import { QuietInput } from '../tasks/TaskPanel'
import { Rhythm } from './Rhythm'
import { Sync } from './Sync'
import { TwoFactorOff, TwoFactorOn } from './TwoFactor'

type SectionKey = 'profile' | 'sync' | 'planning' | 'notifications' | 'workspace' | 'calendars' | 'assistant' | 'data'
const SECTIONS: [SectionKey, Icon][] = ([['profile', UserIcon], ['planning', Waves], ['notifications', Bell], ['workspace', Stack], ['calendars', CalendarDots], ['assistant', Sparkle], ['sync', Devices], ['data', HardDrives]] satisfies [SectionKey, Icon][]).filter(([k]) => k !== 'sync' || !isLocal || !!program)
const BODY: Record<SectionKey, () => ReactNode> = { profile: Profile, sync: Sync, planning: () => <Rhythm />, notifications: Notify, workspace: Workspace, calendars: Calendars, assistant: AssistantSettings, data: DataSettings }

const save = (patch: Parameters<typeof savePrefs>[0]) => void savePrefs(patch).catch(toast.error)

export default function Settings() {
  const t = useT()
  const nav = useNavigate()
  const compact = useCompact()
  const { section } = useParams()
  const current = SECTIONS.find(([k]) => k === section)?.[0] ?? (compact ? null : 'profile')
  const Body = current && BODY[current]
  const list = (
    <nav className={cx('flex flex-col gap-px', !compact && 'w-48 shrink-0')} aria-label={t.settings.title}>
      {SECTIONS.map(([k, I]) => (
        <NavLink key={k} to={`/settings/${k}`} className={cx('flex h-8 items-center gap-2.5 rounded-md px-2 text-ink-2 hover:bg-hover hover:text-ink touch:h-12', current === k && 'bg-active font-medium text-ink')}>
          <I size={17} weight={current === k ? 'fill' : 'regular'} className={cx(current !== k && 'text-ink-3')} /><span className="flex-1">{t.settings.sections[k]}</span>{compact && <CaretRight size={13} className="text-ink-4" />}
        </NavLink>
      ))}
      {!isLocal && (
        <button type="button" onClick={() => void signOut()} className="mt-2 flex h-8 items-center gap-2.5 rounded-md px-2 text-left text-ink-2 hover:bg-hover hover:text-ink touch:h-12">
          <SignOut size={17} className="text-ink-3" />{t.nav.signOut}
        </button>
      )}
    </nav>
  )
  return (
    <Page name={t.settings.title} width="wide">
      <div className="mx-auto max-w-240">
        {compact && current ? (
          <><button type="button" onClick={() => nav('/settings')} className="-ml-1 mb-2 flex h-10 items-center gap-1 text-ink-2"><CaretLeft size={15} />{t.settings.title}</button><PageTitle className="mb-5">{t.settings.sections[current]}</PageTitle>{Body && <Body />}</>
        ) : (
          <>
            <PageTitle className="mb-6">{t.settings.title}</PageTitle>
            <div className="flex gap-14">{list}{!compact && Body && <div key={current} className="page-in min-w-0 max-w-160 flex-1">{current !== 'planning' && <h2 className="mb-3 text-section">{t.settings.sections[current]}</h2>}<Body /></div>}</div>
          </>
        )}
      </div>
    </Page>
  )
}

const Rows = ({ children }: { children: ReactNode }) => <div className="[&>*]:border-b [&>*]:border-line [&>*]:py-2 [&>*:last-child]:border-0">{children}</div>
const Title = ({ children, hint }: { children: ReactNode; hint?: ReactNode }) => <div className="mb-2 mt-9 first:mt-0"><h2 className="text-section">{children}</h2>{hint && <p className="mt-0.5 text-ink-3">{hint}</p>}</div>

// --- profile

function Profile() {
  const t = useT()
  const f = useFormat()
  const p = t.settings.profile
  const me = useMe()
  const prefs = usePrefs()
  const [changing, setChanging] = useState(false)
  const [step, setStep] = useState<'on' | 'off' | null>(null)
  const s2 = t.settings.twoFactor
  const { data: sessions = [] } = useQuery({ queryKey: ['sessions'], queryFn: () => data(http.GET('/api/me/sessions')) })
  const zones = Intl.supportedValuesOf('timeZone').map((z) => ({ id: z, label: z.replace(/_/g, ' ') }))
  const rename = (name: string) => void data(http.PATCH('/api/me', { body: { name } })).then((u) => queryClient.setQueryData(keys.me, u), toast.error)
  const end = (id: string) => void data(http.DELETE('/api/me/sessions/{session_id}', { params: { path: { session_id: id } } })).then(() => refresh('sessions'), toast.error)
  return (
    <>
      <Rows>
        <Field inline label={p.name}><QuietInput value={me.name} label={p.name} placeholder="—" onSave={rename} className="w-60 text-right" /></Field>
        {!isLocal && <Field inline label={p.email}><span className="px-2 text-ink-2">{me.email}</span></Field>}
        <Field inline label={p.language}><Segmented size="sm" label={p.language} value={prefs.locale} onChange={(locale) => save({ locale })} options={[{ value: 'ru', label: 'Русский' }, { value: 'en', label: 'English' }]} /></Field>
        <Field inline label={p.theme}><Segmented size="sm" label={p.theme} value={prefs.theme} onChange={(theme) => save({ theme })} options={(['system', 'light', 'dark'] as const).map((v) => ({ value: v, label: t.nav[v] }))} /></Field>
        <Field inline label={p.timezone}><Combo align="end" items={zones} value={prefs.timezone} onPick={(timezone) => save({ timezone })} trigger={<Button variant="ghost" className="font-normal text-ink!">{prefs.timezone.replace(/_/g, ' ')}</Button>} /></Field>
        <Field inline label={p.weekStart}><Segmented size="sm" label={p.weekStart} value={String(prefs.week_start)} onChange={(v) => save({ week_start: Number(v) as 1 | 7 })} options={[{ value: '1', label: p.monday }, { value: '7', label: p.sunday }]} /></Field>
        {!isLocal && <Field inline label={p.password}><Button size="sm" onClick={() => setChanging(true)}>{p.changePassword}</Button></Field>}
        {!isLocal && (
          <Field inline label={s2.title} hint={me.two_factor ? s2.left(me.recovery_codes_left) : s2.hint}>
            <Button size="sm" onClick={() => setStep(me.two_factor ? 'off' : 'on')}>{me.two_factor ? s2.turnOff : s2.turnOn}</Button>
          </Field>
        )}
      </Rows>
      {!isLocal && <Title>{p.sessions}</Title>}
      {!isLocal && sessions.map((s) => (
        <div key={s.id} className="flex min-h-10 items-center gap-3 border-b border-line last:border-0">
          <span className="min-w-0 flex-1 truncate">{device(s.user_agent)}<span className="ml-2 text-sm text-ink-3">{s.current ? p.thisDevice : p.lastUsed(f.relativeDay(s.last_used_at).toLowerCase())}</span></span>
          <Button size="sm" variant="ghost" onClick={() => (s.current ? void signOut() : end(s.id))}>{s.current ? t.nav.signOut : p.endSession}</Button>
        </div>
      ))}
      {changing && <PasswordDialog onClose={() => setChanging(false)} />}
      {step === 'on' && <TwoFactorOn email={me.email} onClose={() => setStep(null)} />}
      {step === 'off' && <TwoFactorOff onClose={() => setStep(null)} />}
    </>
  )
}

function device(agent: string): string {
  const browser = /ORBIT-Desktop/.test(agent) ? 'ORBIT' : /Edg\//.test(agent) ? 'Edge' : /OPR\//.test(agent) ? 'Opera' : /YaBrowser/.test(agent) ? 'Yandex Browser' : /Firefox\//.test(agent) ? 'Firefox' : /Chrome\//.test(agent) ? 'Chrome' : /Safari\//.test(agent) ? 'Safari' : agent.split('/')[0] || '—'
  const system = /iPhone/.test(agent) ? 'iPhone' : /iPad/.test(agent) ? 'iPad' : /Android/.test(agent) ? 'Android' : /Mac OS/.test(agent) ? 'macOS' : /Windows/.test(agent) ? 'Windows' : /Linux/.test(agent) ? 'Linux' : ''
  return [browser, system].filter(Boolean).join(', ')
}

function PasswordDialog({ onClose }: { onClose: () => void }) {
  const t = useT()
  const p = t.settings.profile
  const [form, setForm] = useState({ current: '', new: '' })
  const change = useMutation({ mutationFn: () => data(http.POST('/api/me/password', { body: form })), onSuccess: () => { toast.show(p.passwordChanged); void refresh('sessions'); onClose() } })
  return (
    <Dialog open size="sm" title={p.changePassword} onOpenChange={(o) => !o && onClose()} footer={<><Button variant="ghost" onClick={onClose}>{t.common.cancel}</Button><Button variant="primary" busy={change.isPending} disabled={!form.current || form.new.length < 8} onClick={() => change.mutate()}>{t.common.save}</Button></>}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (form.current && form.new.length >= 8) change.mutate() }}>
        <Field label={p.current}><Input autoFocus type="password" autoComplete="current-password" aria-label={p.current} value={form.current} onChange={(e) => setForm({ ...form, current: e.target.value })} /></Field>
        <Field label={p.next} hint={t.auth.passwordHint}><Input type="password" autoComplete="new-password" aria-label={p.next} value={form.new} onChange={(e) => setForm({ ...form, new: e.target.value })} /></Field>
        <button type="submit" hidden />
      </form>
    </Dialog>
  )
}

// --- notifications

function Notify() {
  const t = useT()
  const n = t.settings.notify
  const p = usePrefs().notifications
  const { data: push = 'off' } = useQuery({ queryKey: ['push-state'], queryFn: pushState, staleTime: 0 })
  const set = (patch: Partial<Preferences['notifications']>) => save({ notifications: patch as never })
  const toggle = async (on: boolean) => {
    try {
      if (on) { if (await enablePush()) set({ push: true }) } else { await disablePush(); set({ push: false }) }
    } catch (error) { toast.error(error) }
    await refresh('push-state')
  }
  const test = () => void data(http.POST('/api/push/test')).then((r) => toast.show(r.sent ? n.testSent : n.testFailed), toast.error)
  const sw = (key: 'digest' | 'events' | 'blocks' | 'deadlines' | 'weekly_review', label: string) => <Switch checked={p[key]} onChange={(v) => set({ [key]: v })} label={label} />
  return (
    <>
      <Rows>
        <Field inline label={n.enabled} hint={n.enabledHint}><Switch checked={p.enabled} onChange={(enabled) => set({ enabled })} label={n.enabled} /></Field>
        {isDesktop ? <p className="py-3 text-sm text-ink-3">{n.desktop}</p> : <Field inline label={n.push} hint={push === 'blocked' ? n.pushBlocked : push === 'unsupported' ? n.pushUnsupported : n.pushHint}><span className="flex items-center gap-3">{push === 'on' && <Button size="sm" variant="ghost" onClick={test}>{n.test}</Button>}<Switch checked={push === 'on'} disabled={push === 'blocked' || push === 'unsupported' || !p.enabled} onChange={(v) => void toggle(v)} label={n.push} /></span></Field>}
      </Rows>
      <div className={cx('mt-6 transition-opacity', !p.enabled && 'pointer-events-none opacity-40')}>
        <Rows>
          <Field inline label={n.digest} hint={n.digestHint}><span className="flex items-center gap-3">{p.digest && <TimeField required value={p.digest_time} label={n.digest} onChange={(v) => v && set({ digest_time: v })} className="w-17 text-center" />}{sw('digest', n.digest)}</span></Field>
          <Field inline label={n.events}><span className="flex items-center gap-3">{p.events && <Select quiet label={n.events} value={String(p.event_lead_min)} onChange={(v) => set({ event_lead_min: Number(v) })} options={[...new Set([5, 10, 15, 30, 60, p.event_lead_min])].sort((a, b) => a - b).map((v) => ({ value: String(v), label: n.lead(t.common.minutes(v)) }))} />}{sw('events', n.events)}</span></Field>
          <Field inline label={n.blocks}>{sw('blocks', n.blocks)}</Field>
          <Field inline label={n.deadlines} hint={n.deadlinesHint}><span className="flex items-center gap-3">{p.deadlines && <Select quiet label={n.deadlines} value={String(p.deadline_days)} onChange={(v) => set({ deadline_days: Number(v) })} options={[...new Set([1, 2, 3, 5, 7, p.deadline_days])].sort((a, b) => a - b).map((v) => ({ value: String(v), label: n.before(v) }))} />}{sw('deadlines', n.deadlines)}</span></Field>
          <Field inline label={n.review} hint={n.reviewHint}>{sw('weekly_review', n.review)}</Field>
          <Field inline label={n.quiet}><span className="flex items-center gap-1.5"><TimeField required value={p.quiet_start} label={n.quiet} onChange={(v) => v && set({ quiet_start: v })} className="w-17 text-center" />–<TimeField required value={p.quiet_end} label={n.quiet} onChange={(v) => v && set({ quiet_end: v })} className="w-17 text-center" /></span></Field>
          <Field inline label={n.cap}><Select label={n.cap} value={String(p.daily_cap)} onChange={(v) => set({ daily_cap: Number(v) })} options={[...new Set([3, 5, 8, 12, 20, p.daily_cap])].sort((a, b) => a - b).map((v) => ({ value: String(v), label: String(v) }))} /></Field>
        </Rows>
      </div>
    </>
  )
}

// --- areas and sections

function Workspace() {
  const t = useT()
  const w = t.settings.workspace
  const areas = useAreas()
  const prefs = usePrefs()
  const patch = (id: string, body: Partial<Schemas['AreaPatch']>) => void data(http.PATCH('/api/areas/{area_id}', { params: { path: { area_id: id } }, body: body as never })).then(() => refresh('areas'), toast.error)
  const add = () => void data(http.POST('/api/areas', { body: { name: w.newArea, color: 'teal', icon: 'circle' } })).then(() => refresh('areas'), toast.error)
  const remove = (id: string) => void data(http.DELETE('/api/areas/{area_id}', { params: { path: { area_id: id } } })).then(() => refresh('areas', 'courses', 'projects', 'habits', 'goals'), toast.error)
  return (
    <>
      <Title hint={w.areasHint}>{w.areas}</Title>
      {areas.map((a) => (
        <div key={a.id} className="group/a flex min-h-11 items-center gap-2 border-b border-line last:border-0">
          <IconPicker value={a.icon} hue={a.color} size={18} onChange={(icon) => patch(a.id, { icon })} onHue={(color) => patch(a.id, { color })} />
          <QuietInput value={a.name} label={w.areas} onSave={(name) => name && patch(a.id, { name })} className="max-w-80" /><span className="flex-1" />
          <IconButton icon={X} size="sm" label={t.common.delete} onClick={() => remove(a.id)} className="opacity-0 focus-visible:opacity-100 group-hover/a:opacity-100 touch:opacity-100" />
        </div>
      ))}
      <Button size="sm" variant="ghost" icon={Plus} className="-ml-2 mt-2" onClick={add}>{w.addArea}</Button>
      <Title hint={w.modulesHint}>{w.modules}</Title>
      <Rows>
        {(['study', 'projects', 'roadmaps', 'rhythm', 'insights', 'wishlist'] as const).map((k) => <Field key={k} inline label={w.module[k]}><Switch checked={prefs.modules[k]} onChange={(v) => save({ modules: { [k]: v } })} label={w.module[k]} /></Field>)}
        <Field inline label={w.recommendations}><Switch checked={prefs.insights.recommendations} onChange={(recommendations) => save({ insights: { recommendations } })} label={w.recommendations} /></Field>
        <Field inline label={w.welcomeBack} hint={w.welcomeBackHint}><Switch checked={prefs.welcome_back} onChange={(welcome_back) => save({ welcome_back })} label={w.welcomeBack} /></Field>
      </Rows>
    </>
  )
}

// --- calendars

function Calendars() {
  const t = useT()
  const f = useFormat()
  const c = t.settings.calendars
  const [form, setForm] = useState({ name: '', url: '' })
  const { data: sources = [] } = useQuery({ queryKey: ['calendar-sources'], queryFn: () => data(http.GET('/api/calendar-sources')) })
  const { data: feed } = useQuery({ queryKey: ['calendar-feed'], queryFn: () => data(http.GET('/api/me/calendar-token')) })
  const after = () => refresh('calendar-sources', 'events', 'today', 'plan-status')
  const add = useMutation({ mutationFn: () => data(http.POST('/api/calendar-sources', { body: { name: form.name.trim() || new URL(form.url.replace(/^webcal:/, 'https:')).hostname, url: form.url.trim(), color: 'slate', busy: true } })), onSuccess: () => { setForm({ name: '', url: '' }); return after() } })
  const patch = (id: string, body: object) => void data(http.PATCH('/api/calendar-sources/{source_id}', { params: { path: { source_id: id } }, body: body as never })).then(after, toast.error)
  const sync = useMutation({ mutationFn: (id: string) => data(http.POST('/api/calendar-sources/{source_id}/sync', { params: { path: { source_id: id } } })), onSuccess: after })
  const remove = (id: string) => void data(http.DELETE('/api/calendar-sources/{source_id}', { params: { path: { source_id: id } } })).then(after, toast.error)
  const setFeed = (method: 'POST' | 'DELETE') => void (method === 'POST' ? data(http.POST('/api/me/calendar-token')) : data(http.DELETE('/api/me/calendar-token'))).then(() => refresh('calendar-feed'), toast.error)
  const valid = /^(https?|webcal):\/\/.+\..+/.test(form.url.trim())
  return (
    <>
      <Title hint={c.sourcesHint}>{c.sources}</Title>
      {sources.map((s) => (
        <div key={s.id} data-hue={s.color} className="flex min-h-12 items-center gap-2 border-b border-line">
          <IconPicker value="calendar" hue={s.color} size={17} onChange={() => undefined} onHue={(color) => patch(s.id, { color })} />
          <div className="min-w-0 flex-1"><QuietInput value={s.name} label={c.name} onSave={(name) => name && patch(s.id, { name })} className="-ml-0!" /><div className="px-2 text-sm text-ink-3">{s.error ? (t.errors as Record<string, string>)[s.error] ?? t.errors.unknown : s.synced_at && c.synced(`${f.relativeDay(s.synced_at).toLowerCase()}, ${f.time(s.synced_at)}`)}</div></div>
          <IconButton icon={ArrowClockwise} label={c.sync} disabled={sync.isPending} onClick={() => sync.mutate(s.id)} /><IconButton icon={X} label={c.remove} onClick={() => remove(s.id)} />
          <Switch checked={s.enabled} onChange={(enabled) => patch(s.id, { enabled })} label={s.name} />
        </div>
      ))}
      <form className="mt-3 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); if (valid) add.mutate() }}>
        <Input value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} placeholder={c.url} aria-label={c.url} className="min-w-60" /><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder={c.name} aria-label={c.name} />
        <Button type="submit" disabled={!valid} busy={add.isPending}>{c.add}</Button>
      </form>
      <Title hint={c.feedHint}>{c.feed}</Title>
      {feed?.url ? (
        <div className="flex flex-wrap items-center gap-2">
          <Input readOnly value={feed.url} aria-label={c.feed} onFocus={(e) => e.target.select()} className="min-w-60 font-mono text-sm!" />
          <Button icon={Copy} onClick={() => void navigator.clipboard.writeText(feed.url!).then(() => toast.show(t.common.copied))}>{c.copyLink}</Button><Button variant="ghost" onClick={() => setFeed('POST')}>{c.rotate}</Button><Button variant="ghost" onClick={() => setFeed('DELETE')}>{c.revoke}</Button>
        </div>
      ) : <Button onClick={() => setFeed('POST')}>{c.create}</Button>}
    </>
  )
}

// --- assistant

function AssistantSettings() {
  const t = useT()
  const a = t.settings.ai
  const me = useMe()
  const p = usePrefs().assistant
  const [key, setKey] = useState('')
  const set = (patch: Partial<Preferences['assistant']>) => { save({ assistant: patch as never }); void queryClient.invalidateQueries({ queryKey: ['assistant-status'] }) }
  const saveKey = (llm_api_key: string) => void data(http.PATCH('/api/me', { body: { llm_api_key } })).then((u) => { queryClient.setQueryData(keys.me, u as User); setKey(''); void refresh('assistant-status') }, toast.error)
  const [models, setModels] = useState<string[]>([])
  const test = useMutation({
    mutationFn: () => data(http.POST('/api/assistant/test')),
    onSuccess: (r) => { setModels(r.models ?? []); toast.show(r.ok ? a.ok : ((t.errors as Record<string, string>)[r.code ?? ''] ?? t.errors.ai_unavailable), r.ok ? (r.tools === false ? a.noTools : r.model) : r.detail || undefined) },
  })
  const own = p.provider === 'anthropic' || p.provider === 'openai'
  return (
    <>
      <Rows>
        <Field inline label={a.enabled} hint={a.enabledHint}><Switch checked={p.enabled} onChange={(enabled) => set({ enabled })} label={a.enabled} /></Field>
        <Field inline label={a.provider} hint={a.providerHints[p.provider]}><Select label={a.provider} value={p.provider} onChange={(provider) => set({ provider })} options={(['server', 'anthropic', 'openai', 'none'] as const).map((v) => ({ value: v, label: a.providers[v] }))} /></Field>
        {own && <Field inline label={a.model} hint={p.provider === 'anthropic' ? a.modelHint : undefined}><span className="flex items-center"><QuietInput value={p.model} label={a.model} placeholder="—" onSave={(model) => set({ model })} className="w-60 text-right" />{models.length > 0 && <Combo align="end" items={models.map((m) => ({ id: m, label: m }))} value={p.model} onPick={(model) => set({ model })} trigger={<Button size="sm" variant="ghost">{t.common.select}</Button>} />}</span></Field>}
        {own && <Field inline label={a.baseUrl} hint={a.modelHint}><QuietInput value={p.base_url} label={a.baseUrl} placeholder="https://" onSave={(base_url) => set({ base_url })} className="w-72 text-right max-sm:w-44" /></Field>}
        {own && (
          <Field inline label={a.key} hint={a.keyHint}>
            {me.has_llm_key ? <span className="flex items-center gap-2 text-ink-2">{a.keySaved}<Button size="sm" variant="ghost" onClick={() => saveKey('')}>{a.removeKey}</Button></span> : <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (key.trim()) saveKey(key.trim()) }}><Input type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} aria-label={a.key} className="w-48" /><Button type="submit" disabled={!key.trim()}>{t.common.save}</Button></form>}
          </Field>
        )}
        {p.provider !== 'none' && <Field inline label={a.connection}><Button size="sm" busy={test.isPending} onClick={() => test.mutate()}>{a.test}</Button></Field>}
        <Field inline label={a.approvals} hint={a.approvalHints[p.approvals]}><Select label={a.approvals} value={p.approvals} onChange={(approvals) => set({ approvals })} options={(['confirm', 'auto_safe'] as const).map((v) => ({ value: v, label: a.approval[v] }))} /></Field>
        <Field inline label={a.imports} hint={a.importsHint}><Switch checked={p.use_for_imports} onChange={(use_for_imports) => set({ use_for_imports })} label={a.imports} /></Field>
      </Rows>
    </>
  )
}

// --- data

type TrashItem = Schemas['TrashItem']
const RESTORE: Record<TrashItem['type'], (id: string) => Promise<unknown>> = {
  task: (id) => data(http.POST('/api/tasks/restore', { body: { ids: [id] } })), course: (id) => data(http.POST('/api/courses/{course_id}/restore', { params: { path: { course_id: id } } })), project: (id) => data(http.POST('/api/projects/{project_id}/restore', { params: { path: { project_id: id } } })),
  event: (id) => data(http.POST('/api/events/{event_id}/restore', { params: { path: { event_id: id } } })), goal: (id) => data(http.POST('/api/goals/{goal_id}/restore', { params: { path: { goal_id: id } } })), habit: (id) => data(http.POST('/api/habits/{habit_id}/restore', { params: { path: { habit_id: id } } })),
  page: (id) => data(http.POST('/api/pages/{page_id}/restore', { params: { path: { page_id: id } } })),
}

function DataSettings() {
  const t = useT()
  const f = useFormat()
  const d = t.settings.data
  const nav = useNavigate()
  const file = useRef<HTMLInputElement>(null)
  const [archive, setArchive] = useState<File | null>(null)
  const [asking, setAsking] = useState<'trash' | 'clear' | 'account' | null>(null)
  const [password, setPassword] = useState('')
  const { data: trash = [] } = useQuery({ queryKey: ['trash'], queryFn: () => data(http.GET('/api/trash')), staleTime: 0 })
  const { data: usage } = useQuery({ queryKey: ['files-usage'], queryFn: () => data(http.GET('/api/files/usage')) })
  const reload = async () => { queryClient.setQueryData(keys.open, await openApp()); await refreshWorkspace(); await refresh('trash', 'files-usage', 'imports') }
  const restore = (x: TrashItem) => void RESTORE[x.type](x.id).then(reload, toast.error)
  const upload = useMutation({
    mutationFn: async (mode: 'merge' | 'replace') => {
      const body = new FormData()
      body.append('file', archive!)
      return data(http.POST('/api/portability/restore' as never, { params: { query: { mode } }, body, bodySerializer: (b: unknown) => b as FormData } as never))
    },
    onSuccess: async () => { setArchive(null); toast.show(d.restored); await reload() },
  })
  const { data: state } = useQuery({ queryKey: ['sample'], queryFn: () => data(http.GET('/api/imports/sample')) })
  const sample = useMutation({ mutationFn: (add: boolean) => (add ? data(http.POST('/api/imports/sample')) : data(http.DELETE('/api/imports/sample'))) as Promise<unknown>, onSuccess: async (_r, add) => { await Promise.all([reload(), refresh('sample')]); if (add) nav('/') } })
  const confirm = {
    trash: () => void data(http.POST('/api/trash/purge')).then(() => refresh('trash'), toast.error),
    clear: () => void data(http.DELETE('/api/portability/workspace' as never, { body: { confirm: 'delete' } } as never)).then(reload, toast.error),
  }
  const removeAccount = useMutation({ mutationFn: () => data(http.POST('/api/me/delete', { body: { password } })), onSuccess: () => { network.forget(); queryClient.clear(); location.assign('/login') } })
  useEffect(() => { if (asking !== 'account') setPassword('') }, [asking])
  return (
    <>
      <Rows>
        <Field inline label={d.export} hint={d.exportHint}><a href="/api/portability/export" download className="inline-flex h-8 items-center gap-1.5 rounded-md px-3 font-medium shadow-[inset_0_0_0_1px_var(--line-strong)] hover:bg-hover touch:h-10"><DownloadSimple size={16} />{d.exportAction}</a></Field>
        <Field inline label={d.csv}><a href="/api/portability/tasks.csv" download className="inline-flex h-8 items-center gap-1.5 rounded-md px-3 text-ink-2 hover:bg-hover touch:h-10"><DownloadSimple size={16} />CSV</a></Field>
        <Field inline label={d.restore} hint={archive ? archive.name : d.restoreHint}>
          <input ref={file} type="file" accept=".zip" hidden onChange={(e) => { setArchive(e.target.files?.[0] ?? null); e.target.value = '' }} />
          {archive ? <span className="flex gap-2"><Button size="sm" busy={upload.isPending} onClick={() => upload.mutate('merge')}>{d.merge}</Button><Button size="sm" variant="danger" disabled={upload.isPending} onClick={() => upload.mutate('replace')}>{d.replace}</Button><IconButton icon={X} size="sm" label={t.common.cancel} onClick={() => setArchive(null)} /></span> : <Button size="sm" icon={UploadSimple} onClick={() => file.current?.click()}>{d.chooseArchive}</Button>}
        </Field>
        <Field inline label={d.sample} hint={d.sampleHint}>{state && <Button size="sm" busy={sample.isPending} onClick={() => sample.mutate(!state.active)}>{state.active ? d.removeSample : d.addSample}</Button>}</Field>
      </Rows>
      {!!usage?.bytes && <p className="mt-2 text-sm text-ink-3">{d.storage(`${f.number(usage.bytes / 1048576, 1)} ${f.locale === 'ru' ? 'МБ' : 'MB'}`)}</p>}
      <Title hint={d.trashHint}><span className="flex items-center justify-between">{d.trash}{trash.length > 0 && <Button size="sm" variant="ghost" icon={Trash} onClick={() => setAsking('trash')}>{d.emptyTrash}</Button>}</span></Title>
      {!trash.length && <p className="text-ink-3">{d.trashEmpty}</p>}
      {trash.slice(0, 100).map((x) => (
        <div key={x.type + x.id} className="flex min-h-10 items-center gap-3 border-b border-line last:border-0"><Glyph name={{ task: 'list', course: 'graduation', project: 'kanban', event: 'calendar', goal: 'target', habit: 'heart', page: 'file' }[x.type]} size={16} className="text-ink-3" /><span className="min-w-0 flex-1 truncate">{x.title || t.common.untitled}</span><span className="text-sm text-ink-3 max-sm:hidden">{d.until(f.dayShort(x.purge_on))}</span><Button size="sm" variant="ghost" onClick={() => restore(x)}>{t.common.restore}</Button></div>
      ))}
      <div className="mt-10 flex flex-wrap gap-2 border-t border-line pt-5"><Button variant="danger" onClick={() => setAsking('clear')}>{d.clear}</Button><Button variant="danger" onClick={() => setAsking('account')}>{d.deleteAccount}</Button></div>
      <Confirm open={asking === 'trash'} onOpenChange={(o) => !o && setAsking(null)} title={d.emptyTrash} text={d.emptyTrashText} action={d.emptyTrash} onConfirm={confirm.trash} />
      <Confirm open={asking === 'clear'} onOpenChange={(o) => !o && setAsking(null)} title={d.clear} text={d.clearText} action={d.clear} onConfirm={confirm.clear} />
      <Dialog open={asking === 'account'} onOpenChange={(o) => !o && setAsking(null)} size="sm" title={d.deleteAccount} description={d.deleteText} footer={<><Button variant="ghost" onClick={() => setAsking(null)}>{t.common.cancel}</Button><Button variant="danger" disabled={!password} busy={removeAccount.isPending} onClick={() => removeAccount.mutate()}>{d.deleteAccount}</Button></>}>
        <Field label={d.confirmPassword}><Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} aria-label={d.confirmPassword} /></Field>
      </Dialog>
    </>
  )
}
