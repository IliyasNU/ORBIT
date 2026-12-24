import { X } from '@phosphor-icons/react'
import { addDays } from 'date-fns'
import { AnimatePresence } from 'motion/react'
import * as motion from 'motion/react-m'
import { useRef } from 'react'
import { useNavigate } from 'react-router'
import { type Action, type Recommendation, unmute, useApplyRecommendation, useMuteRecommendation } from '@/api/insights'
import { useContextOf } from '@/app/session'
import { useT } from '@/i18n'
import { toDate, useFormat } from '@/lib/format'
import { row } from '@/lib/motion'
import { Button, IconButton, Menu, toast } from '@/ui'
import { Part } from './Part'

const VISIBLE = 3

type Wording = { title: string; text: string; action: string; done: string }

/** The server sends codes and numbers; here they become sentences. A code this version does not know is left out. */
function useWording(): (r: Recommendation) => Wording | null {
  const t = useT()
  const f = useFormat()
  const contextOf = useContextOf()
  const w = t.insights.recs
  const parts = t.insights.parts
  return (r) => {
    // biome-ignore lint: every code has parameters of its own
    const p = r.params as any
    const week = p.week ? toDate(p.week) : null
    switch (r.code) {
      case 'crunch_week': return w.crunch_week(week ? f.span(week, addDays(week, 6)) : '', f.hours(p.demand), f.hours(p.capacity), contextOf({ course_id: p.group, project_id: p.group })?.title ?? null, p.deadlines)
      case 'estimates_off': return w.estimates_off(p.title, p.ratio, p.count, p.tasks)
      case 'target_unreachable': return w.target_unreachable(p.title, f.percent(p.target), f.percent(p.ceiling), f.percent((r.action as Action).target ?? p.ceiling))
      case 'target_tight': return w.target_tight(p.title, f.percent(p.needed), f.percent(p.current), f.percent(p.target))
      case 'peak_differs': return w.peak_differs(parts[p.peak] ?? '', parts[p.configured] ?? '')
      case 'plan_too_big': return w.plan_too_big(f.percent(p.share * 100), f.duration(p.current), f.duration(p.suggested))
      case 'project_idle': return w.project_idle(p.title, p.days)
      case 'habit_target': return w.habit_target(p.title, p.real, p.target, p.suggested)
      default: return null
    }
  }
}

/** What was noticed, the evidence and one step that really does it. The next one moves up when one is settled. */
export function Recommendations({ items }: { items: Recommendation[] }) {
  const t = useT()
  const w = t.insights.recs
  const nav = useNavigate()
  const wording = useWording()
  const apply = useApplyRecommendation()
  const mute = useMuteRecommendation()
  const box = useRef<HTMLDivElement>(null)
  const rows = items.map((r) => ({ r, text: wording(r) })).filter((x): x is { r: Recommendation; text: Wording } => x.text !== null)
  // The row that had the focus is gone; the keyboard goes on with the one that took its place.
  const settle = () => setTimeout(() => { if (document.activeElement === document.body) box.current?.querySelector<HTMLElement>('[data-act]')?.focus({ preventScroll: true }) }, 260)
  const carryOut = (r: Recommendation, text: Wording) => {
    const action = r.action as Action
    if (action.type === 'open') { nav(action.link ?? '/plan'); return }
    apply.mutate(r, {
      onSuccess: ({ undo }) => {
        settle()
        if (undo) toast.undo(text.done, () => void undo().then(() => toast.show(w.undone), toast.error), text.title)
        else toast.show(text.done)
      },
    })
  }
  const hide = (r: Recommendation, kind: boolean, title: string) => {
    mute.mutate({ r, kind }, { onSuccess: settle })
    toast.undo(kind ? w.hiddenKind : w.hidden, () => void unmute(kind ? r.code : r.key).catch(toast.error), kind ? undefined : title)
  }
  if (!rows.length) return null
  return (
    <Part title={w.title}>
      <div ref={box} className="-my-2.5">
        <AnimatePresence initial={false}>
          {rows.slice(0, VISIBLE).map(({ r, text }) => (
            <motion.article key={r.key} {...row} className="overflow-y-clip">
              <div className="flex gap-x-6 gap-y-2.5 py-2.5 @max-2xl:flex-col">
                <div className="min-w-0 flex-1 text-pretty @2xl:pt-1.25">
                  <h3 className="font-medium">{text.title}</h3>
                  <p className="mt-0.5 max-w-112 text-ink-2">{text.text}</p>
                </div>
                <div className="flex shrink-0 items-start gap-1 @max-2xl:-mr-2 @max-2xl:justify-between">
                  {(r.action as Action).type === 'open'
                    ? <Button data-act onClick={() => carryOut(r, text)}>{text.action}</Button>
                    : <Button data-act variant="ghost" busy={apply.isPending && apply.variables?.key === r.key} onClick={() => carryOut(r, text)} className="proposal text-ink!">{text.action}</Button>}
                  <Menu items={[{ label: w.hideOne, onSelect: () => hide(r, false, text.title) }, { label: w.hideKind, onSelect: () => hide(r, true, text.title) }]}>
                    <IconButton icon={X} label={w.hide} className="@2xl:-mr-2" />
                  </Menu>
                </div>
              </div>
            </motion.article>
          ))}
        </AnimatePresence>
      </div>
    </Part>
  )
}
