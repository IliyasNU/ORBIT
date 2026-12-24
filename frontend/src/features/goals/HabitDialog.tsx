import { type ReactNode, useState } from 'react'
import { type HabitFields, useCreateHabit, useDeleteHabit, useGoals, useUpdateHabit } from '@/api/rhythm'
import type { Habit } from '@/api/types'
import { useAreas } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { Button, Combo, Dialog, DurationField, HUES, IconPicker, Input, Segmented, Switch, TimeField } from '@/ui'
import { WeekdayPicker } from '../plan/EventDialog'
import { readRhythm } from './phrase'

type When = 'any' | 'morning' | 'day' | 'evening' | 'exact'

/** Everything about one habit. New habits start with a modest rhythm: it is easier to add than to give up. */
export function HabitDialog({ habit, title: initial = '', used, onClose }: { habit?: Habit; title?: string; used: string[]; onClose: () => void }) {
  const t = useT()
  const e = t.goals.editor
  const areas = useAreas()
  const { data: goals = [] } = useGoals()
  const create = useCreateHabit()
  const update = useUpdateHabit()
  const remove = useDeleteHabit()
  // «Казахский по будням 20 мин» already says everything the form would ask.
  const [said] = useState(() => (habit ? null : readRhythm(initial)))
  const [title, setTitle] = useState(habit?.title ?? said?.title ?? '')
  const [color, setColor] = useState(habit?.color ?? (HUES.slice(0, 8).find((h) => !used.includes(h)) ?? 'green'))
  const [icon, setIcon] = useState(habit?.icon ?? '')
  const [mode, setMode] = useState<'count' | 'days'>(habit?.weekdays.length || said?.weekdays ? 'days' : 'count')
  const [perWeek, setPerWeek] = useState(habit?.per_week ?? said?.perWeek ?? 3)
  const [weekdays, setWeekdays] = useState<number[]>(habit?.weekdays.length ? habit.weekdays : (said?.weekdays ?? [1, 3, 5]))
  const [duration, setDuration] = useState(habit?.duration_min ?? said?.minutes ?? 30)
  const [when, setWhen] = useState<When>(habit?.fixed_time || said?.time ? 'exact' : (habit?.window ?? said?.window ?? 'any'))
  const [time, setTime] = useState(habit?.fixed_time?.slice(0, 5) ?? said?.time ?? '08:00')
  const [inPlan, setInPlan] = useState(habit?.in_plan ?? false)
  const [paused, setPaused] = useState(habit?.paused ?? false)
  const [goalId, setGoalId] = useState(habit?.goal_id ?? null)
  const [areaId, setAreaId] = useState(habit?.area_id ?? null)
  const [invalid, setInvalid] = useState(false)
  const [touch] = useState(() => matchMedia('(hover: none)').matches)
  const goal = goals.find((x) => x.id === goalId)
  const area = areas.find((x) => x.id === areaId)

  const understand = () => {
    const x = habit ? null : readRhythm(title)
    if (!x || x.title === title.trim()) return
    setTitle(x.title)
    if (x.weekdays) { setMode('days'); setWeekdays(x.weekdays) } else if (x.perWeek) { setMode('count'); setPerWeek(x.perWeek) }
    if (x.minutes) setDuration(x.minutes)
    if (x.time) { setWhen('exact'); setTime(x.time) } else if (x.window) setWhen(x.window)
  }
  const save = () => {
    if (!title.trim()) { setInvalid(true); return }
    const body: HabitFields & { title: string } = {
      title: title.trim(), color, icon, weekdays: mode === 'days' ? weekdays : [], per_week: mode === 'days' ? weekdays.length : perWeek, duration_min: duration,
      window: when === 'exact' ? 'any' : when, fixed_time: when === 'exact' ? time : null, in_plan: inPlan, paused, goal_id: goalId, area_id: areaId,
    }
    if (habit) { update.mutate({ id: habit.id, ...body }); onClose() } else create.mutate(body, { onSuccess: onClose })
  }

  return (
    <Dialog
      open onOpenChange={(o) => !o && onClose()} title={habit ? e.edit : e.create}
      footer={
        <>
          {habit && <Button variant="ghost" className="-ml-2 mr-auto" onClick={() => { remove.mutate(habit); onClose() }}>{t.common.delete}</Button>}
          <Button variant="ghost" onClick={onClose}>{t.common.cancel}</Button>
          <Button variant="primary" busy={create.isPending} onClick={save}>{habit ? t.common.save : t.common.create}</Button>
        </>
      }
    >
      {/* On phones the form itself takes the focus: no keyboard until the title is tapped. */}
      <form ref={(el) => { if (el && touch && !el.contains(document.activeElement)) el.focus() }} tabIndex={-1} className="outline-none" onSubmit={(x) => { x.preventDefault(); save() }}>
        <div className="flex items-center gap-2">
          <span className="-ml-1.5"><IconPicker value={icon || 'circle'} onChange={(i) => setIcon(i === 'circle' ? '' : i)} hue={color} onHue={setColor} size={22} /></span>
          <Input autoFocus={!touch} value={title} maxLength={160} aria-invalid={invalid && !title.trim()} aria-label={e.title} placeholder={e.title} onChange={(x) => setTitle(x.target.value)} onBlur={understand} className="h-10" />
        </div>

        <div className="mt-4 divide-y divide-line">
          <Line label={e.often}>
            <Segmented size="sm" label={e.often} value={mode} onChange={setMode} options={[{ value: 'count', label: e.anyDays }, { value: 'days', label: e.chosenDays }]} />
            <div className="flex w-full flex-wrap items-center justify-between gap-x-4 gap-y-1">
              <span className="text-sm text-ink-3">{e.times(mode === 'days' ? weekdays.length : perWeek)}</span>
              {mode === 'days' ? <WeekdayPicker value={weekdays} onChange={(d) => d.length && setWeekdays(d)} label={e.chosenDays} /> : (
                <div role="radiogroup" aria-label={e.often} className="flex gap-1 max-sm:w-full max-sm:justify-between">
                  {[1, 2, 3, 4, 5, 6, 7].map((x) => (
                    <button key={x} type="button" role="radio" aria-checked={perWeek === x} onClick={() => setPerWeek(x)} className={cx('grid size-8 place-items-center rounded-full text-sm tabular-nums transition-colors touch:size-10', perWeek === x ? 'bg-ink text-inverse' : 'text-ink-2 hover:bg-hover')}>{x}</button>
                  ))}
                </div>
              )}
            </div>
          </Line>
          <Line label={e.when}>
            <Segmented<When> size="sm" label={e.when} value={when} onChange={setWhen} className="max-sm:w-full max-sm:*:flex-1 max-sm:*:px-1" options={[{ value: 'any', label: e.any }, { value: 'morning', label: e.morning }, { value: 'day', label: e.day }, { value: 'evening', label: e.evening }, { value: 'exact', label: e.exact }]} />
            {when === 'exact' && <TimeField required value={time} label={e.time} onChange={(v) => v && setTime(v)} className="w-18 text-center" />}
          </Line>
          <Line label={e.duration}><DurationField value={duration} label={e.duration} onChange={(v) => v && setDuration(Math.min(480, v))} className="w-26 text-right" /></Line>
          <Line label={e.inPlan} hint={e.inPlanHint}><Switch checked={inPlan} onChange={setInPlan} label={e.inPlan} /></Line>
          <Line label={e.goal}>
            <Combo
              align="end" value={goalId ?? ''} onPick={(id) => setGoalId(id || null)} items={[{ id: '', label: e.noGoal }, ...goals.filter((x) => x.status === 'active' || x.id === goalId).map((x) => ({ id: x.id, label: x.title, hue: areas.find((a) => a.id === x.area_id)?.color }))]}
              trigger={<Button variant="ghost" className="-mr-2 max-w-64 px-2 font-normal"><span className={cx('truncate', !goal && 'text-ink-4')}>{goal?.title ?? e.noGoal}</span></Button>}
            />
          </Line>
          <Line label={t.goals.area}>
            <Combo
              align="end" value={areaId ?? ''} onPick={(id) => setAreaId(id || null)} items={[{ id: '', label: t.goals.noArea }, ...areas.map((a) => ({ id: a.id, label: a.name, hue: a.color }))]}
              trigger={<Button variant="ghost" className="-mr-2 max-w-64 px-2 font-normal">{area && <span data-hue={area.color} className="size-2 rounded-full bg-hue" />}<span className={cx('truncate', !area && 'text-ink-4')}>{area?.name ?? t.goals.noArea}</span></Button>}
            />
          </Line>
          {habit && <Line label={e.pause} hint={e.pauseHint}><Switch checked={paused} onChange={setPaused} label={e.pause} /></Line>}
        </div>
        <button type="submit" hidden />
      </form>
    </Dialog>
  )
}

function Line({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="flex min-h-12 flex-wrap items-center justify-between gap-x-6 gap-y-2 py-2">
      <div className="min-w-0 max-w-88 flex-1"><div>{label}</div>{hint && <p className="mt-0.5 text-sm text-ink-3">{hint}</p>}</div>
      {children}
    </div>
  )
}
