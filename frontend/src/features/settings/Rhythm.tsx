import { useState } from 'react'
import type { Preferences } from '@/api/types'
import { savePrefs, usePrefs } from '@/app/session'
import { useT } from '@/i18n'
import { useFormat } from '@/lib/format'
import { DurationField, Field, Segmented, Select, Slider, Switch, TimeField, toast } from '@/ui'
import { WeekWindows, type Windows } from './WeekWindows'

type Planning = Preferences['planning']
const save = (planning: Partial<Planning>) => void savePrefs({ planning: planning as never }).catch(toast.error)
const span = (w: { start: string; end: string }) => { const m = (v: string) => { const [h = 0, x = 0] = v.split(':').map(Number); return h * 60 + x }; return (w.end.startsWith('23:59') ? 1440 : m(w.end)) - m(w.start) }

/** The part of planning preferences that describes a person. The same editor serves onboarding and settings. */
export function Rhythm({ short }: { short?: boolean }) {
  const t = useT()
  const f = useFormat()
  const r = t.settings.rhythm
  const p = usePrefs().planning
  const [focus, setFocus] = useState(p.max_focus_min)
  const days = Object.values(p.windows).map((ws) => ws!.reduce((s, w) => s + span(w), 0))
  const total = days.reduce((a, b) => a + b, 0)
  const real = days.reduce((s, d) => s + Math.min(d, focus), 0)
  const copy = () => save({ windows: Object.fromEntries(['2', '3', '4', '5'].map((d) => [d, p.windows['1']])) as Windows })
  return (
    <div className="flex flex-col gap-7">
      <section>
        <div className="mb-1 flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
          <h3 className="font-medium">{r.windows}</h3>
          <div className="flex items-center gap-4 text-sm text-ink-2">
            <label className="flex items-center gap-2">{r.wake}<TimeField required value={p.wake} label={r.wake} onChange={(v) => v && save({ wake: v })} className="w-17 text-center" /></label>
            <label className="flex items-center gap-2">{r.sleep}<TimeField required value={p.sleep} label={r.sleep} onChange={(v) => v && save({ sleep: v })} className="w-17 text-center" /></label>
          </div>
        </div>
        <p className="mb-3 text-sm text-ink-3">{r.windowsHint}</p>
        <WeekWindows value={p.windows} wake={p.wake} sleep={p.sleep} onChange={(windows) => save({ windows })} />
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 pl-9 text-sm text-ink-3"><span>{r.total(f.hours(total), f.hours(real))}</span><button type="button" onClick={copy} className="hover:text-ink">{r.copy}</button></div>
      </section>
      <section className="grid gap-x-10 gap-y-6 sm:grid-cols-2">
        <Field label={r.focus} hint={r.focusHint}><div className="flex items-center gap-3"><Slider label={r.focus} text={f.duration(focus)} min={60} max={600} step={30} value={focus} onChange={setFocus} onCommit={(v) => save({ max_focus_min: v })} /><span className="w-18 shrink-0 text-right font-medium tabular-nums">{f.duration(focus)}</span></div></Field>
        <Field label={r.block} hint={r.blockHint}><Segmented label={r.block} className="self-start" value={String([25, 45, 60, 90].reduce((a, b) => (Math.abs(b - p.block_min) < Math.abs(a - p.block_min) ? b : a)))} onChange={(v) => save({ block_min: Number(v), block_max: Math.max(Number(v), Math.round((Number(v) * 1.5) / 5) * 5), block_floor: Math.min(25, Number(v)) })} options={[25, 45, 60, 90].map((v) => ({ value: String(v), label: f.duration(v) }))} /></Field>
        <Field label={r.peak}><Segmented label={r.peak} className="self-start" value={p.peak} onChange={(peak) => save({ peak })} options={(['morning', 'afternoon', 'evening', 'any'] as const).map((v) => ({ value: v, label: r.peaks[v] }))} /></Field>
        {!short && <Field label={r.autopilot} hint={r.autopilotHints[p.autopilot]}><Select label={r.autopilot} className="w-60" value={p.autopilot} onChange={(autopilot) => save({ autopilot })} options={(['off', 'suggest', 'auto'] as const).map((v) => ({ value: v, label: r.autopilots[v] }))} /></Field>}
      </section>
      {!short && (
        <section>
          <h3 className="mb-1 font-medium">{r.more}</h3>
          <Field inline label={r.buffer}><DurationField value={p.buffer_min || null} label={r.buffer} placeholder={f.duration(0)} onChange={(v) => save({ buffer_min: Math.min(60, v ?? 0) })} className="w-28 text-right" /></Field>
          <Field inline label={r.horizon}><Select label={r.horizon} value={String(p.horizon_days)} onChange={(v) => save({ horizon_days: Number(v) })} options={[...new Set([7, 14, 21, 28, p.horizon_days])].sort((a, b) => a - b).map((v) => ({ value: String(v), label: r.days(v) }))} /></Field>
          <Field inline label={r.margin}><Select label={r.margin} value={String(p.deadline_buffer_days)} onChange={(v) => save({ deadline_buffer_days: Number(v) })} options={[0, 1, 2, 3, 4, 5].map((v) => ({ value: String(v), label: r.days(v) }))} /></Field>
          <Field inline label={r.stretch} hint={r.stretchHint}><Switch checked={p.allow_stretch} onChange={(allow_stretch) => save({ allow_stretch })} label={r.stretch} /></Field>
          <h3 className="mb-0.5 mt-6 font-medium">{r.estimates}</h3>
          <p className="mb-2 text-sm text-ink-3">{r.estimatesHint}</p>
          <div className="grid gap-x-10 sm:grid-cols-2">
            {(['task', 'assignment', 'lab', 'reading', 'quiz', 'exam', 'project', 'presentation', 'step'] as const).map((k) => <Field key={k} inline label={t.kinds[k]}><DurationField value={p.estimates[k] ?? null} label={t.kinds[k]} onChange={(v) => v && save({ estimates: { [k]: v } })} className="w-28 text-right" /></Field>)}
          </div>
        </section>
      )}
    </div>
  )
}
