import { ArrowCounterClockwise, ArrowUpRight, Check, DotsThree, MinusCircle, Trash } from '@phosphor-icons/react'
import { differenceInCalendarDays } from 'date-fns'
import { AnimatePresence } from 'motion/react'
import * as motion from 'motion/react-m'
import { type FormEvent, useEffect, useRef, useState } from 'react'
import { useGoals } from '@/api/rhythm'
import { undoWish, useBuyWish, useDeleteWish, useDropWish, useReconsiderWish, useUpdateWish, type Wish, type WishPatch } from '@/api/wishlist'
import { useCourses, useProjects } from '@/app/session'
import { useT } from '@/i18n'
import { useAutosave } from '@/lib/autosave'
import { cx } from '@/lib/cx'
import { isoDay, toDate, useFormat } from '@/lib/format'
import { row } from '@/lib/motion'
import { useToday } from '@/lib/now'
import { Button, Combo, type ComboItem, ContextMenu, DatePicker, IconButton, InlineEdit, Input, Menu, type MenuEntry, Popover, PropertyButton, TaskCheck, TextArea, toast } from '@/ui'
import { parseNumber } from '../goals/NumberInput'
import { QuietInput } from '../tasks/TaskPanel'
import { focusRow } from '../tasks/TaskRow'
import { MoneyInput } from './MoneyInput'
import { sign, useMoney } from './money'

const host = (url: string) => url.replace(/^https?:\/\/(www\.)?/i, '').split(/[/?#]/)[0]

/** The reasons behind the advice, in the words of the person rather than of the rules. */
export function useReasons() {
  const t = useT()
  const f = useFormat()
  const money = useMoney()
  const today = useToday()
  const goals = useGoals().data
  const projects = useProjects()
  const r = t.wishlist.reasons
  return (x: Wish): string => {
    const other = projects.find((p) => p.id === x.project_id)?.title ?? goals?.find((g) => g.id === x.goal_id)?.title
    // biome-ignore lint: every reason has fields of its own
    const words = (x.advice.reasons as any[]).map((y) => {
      switch (y.code) {
        case 'for_course': return r.for_course(y.title)
        case 'needed_by': return differenceInCalendarDays(toDate(y.date), today) <= 0 ? r.needed_now : r.needed_by(f.day(y.date))
        case 'fits_budget': return r.fits_budget(money(y.left, x.currency))
        case 'over_budget': return r.over_budget(y.months)
        case 'no_price': return r.no_price
        case 'cooling_off': return r.cooling_off(f.day(y.date))
        case 'still_wanted': return r.still_wanted
        default: return ''
      }
    })
    const line = [other && r.for_other(other), ...words].filter(Boolean).join('\u00a0· ')
    return line.charAt(0).toUpperCase() + line.slice(1)
  }
}

type Props = { wish: Wish; open: boolean; lit: boolean; onOpen: (open: boolean) => void; onLook: (wish: Wish | null) => void }

export function WishRow({ wish, open, lit, onOpen, onLook }: Props) {
  const t = useT()
  const f = useFormat()
  const money = useMoney()
  const w = t.wishlist
  const today = useToday()
  const reasons = useReasons()
  const update = useUpdateWish()
  const buy = useBuyWish()
  const drop = useDropWish()
  const remove = useDeleteWish()
  const reconsider = useReconsiderWish()
  const [asking, setAsking] = useState(false)
  const [bought, setBought] = useState(false)
  const head = useRef<HTMLDivElement>(null)
  const considering = wish.status === 'considering'
  const patch = (p: WishPatch) => update.mutate({ id: wish.id, ...p })
  // The ring closes before the row leaves the list.
  const pay = (paid: number | null) => {
    setAsking(false)
    setBought(true)
    setTimeout(() => { onOpen(false); buy.mutate({ wish, paid, day: isoDay(today) }); toast.undo(paid === null ? w.boughtToast : w.boughtFor(money(paid, wish.currency)), () => { setBought(false); undoWish({ ...wish, status: 'bought' }) }, wish.title) }, 750)
  }
  const letGo = () => { onOpen(false); drop.mutate(wish); toast.undo(w.droppedToast, () => undoWish({ ...wish, status: 'dropped' }), wish.title) }
  const back = () => { reconsider.mutate(wish); toast.show(w.returned, wish.title) }

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented || document.querySelector('[role=dialog][data-state=open],[role=menu][data-state=open],[role=listbox]')) return
      onOpen(false)
      head.current?.focus()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const menu: MenuEntry[] = [
    ...(considering ? [{ icon: Check, label: w.buy, onSelect: () => setTimeout(() => setAsking(true), 60) }, { icon: MinusCircle, label: w.letGo, onSelect: letGo }] : [{ icon: ArrowCounterClockwise, label: w.reconsider, onSelect: back }]),
    !!wish.url && { icon: ArrowUpRight, label: w.openLink, onSelect: () => window.open(wish.url, '_blank', 'noopener') },
    { type: 'separator' },
    { icon: Trash, label: t.common.delete, danger: true, onSelect: () => remove.mutate(wish) },
  ]
  const why = wish.note.trim().split('\n')[0]
  const price = wish.price === null ? '' : money(wish.price, wish.currency)

  return (
    <div onPointerEnter={() => onLook(wish)} onPointerLeave={() => onLook(null)}>
      <ContextMenu items={menu}>
        <div
          ref={head} data-row data-wish={wish.id} tabIndex={0} aria-current={open || undefined} aria-label={[wish.title, price].filter(Boolean).join(', ')} onClick={() => onOpen(!open)}
          onFocus={(e) => e.target === e.currentTarget && onLook(wish)} onBlur={() => onLook(null)}
          onKeyDown={(e) => {
            if (e.target !== e.currentTarget) return
            if (e.code === 'ArrowDown' || e.code === 'ArrowUp') { e.preventDefault(); focusRow(e.currentTarget, e.code === 'ArrowDown' ? 1 : -1) }
            else if (e.code === 'Enter' || e.code === 'Space') { e.preventDefault(); onOpen(!open) }
            else if (e.code === 'Backspace' || e.code === 'Delete') { e.preventDefault(); remove.mutate(wish) }
          }}
          className={cx('group/row relative -mx-2 flex items-start gap-3 rounded-lg px-2 py-2.5 outline-offset-[-2px] transition-colors duration-300', lit ? 'bg-active' : !open && 'hover:bg-hover hover:duration-100')}
        >
          <Popover
            open={asking} onOpenChange={setAsking} className="w-68 p-3.5"
            anchor={<span className="mt-px grid size-5 shrink-0 place-items-center" onClick={(e) => e.stopPropagation()}><TaskCheck done={bought || wish.status === 'bought'} dropped={wish.status === 'dropped'} label={`${considering ? w.buy : w.reconsider}: ${wish.title}`} onChange={() => (considering ? setAsking(true) : back())} /></span>}
          >
            <Pay wish={wish} onPay={pay} />
          </Popover>
          <div className="min-w-0 flex-1" onClick={(e) => open && e.stopPropagation()}>
            <div className="flex items-start gap-4">
              <div className="flex min-w-0 flex-1 items-baseline gap-2">
                {open ? <InlineEdit value={wish.title} label={t.common.title} onSave={(title) => patch({ title })} className="font-medium" />
                  : <span className={cx('truncate max-sm:line-clamp-2 max-sm:whitespace-normal', considering ? 'font-medium' : 'text-ink-2')}>{wish.title}</span>}
                {!open && wish.url && <a href={wish.url} target="_blank" rel="noopener noreferrer" title={wish.url} onClick={(e) => e.stopPropagation()} className="flex shrink-0 items-center gap-0.5 text-sm text-ink-3 hover:text-ink max-sm:hidden">{host(wish.url)}<ArrowUpRight size={11} /></a>}
              </div>
              <div className="flex shrink-0 items-start tabular-nums" onClick={(e) => (open || wish.status === 'bought') && e.stopPropagation()}>
                {wish.status === 'bought'
                  ? <MoneyInput value={wish.paid} currency={wish.currency} label={w.paid} placeholder={w.noPrice} onSave={(paid) => buy.mutate({ wish, paid, day: wish.bought_on ?? isoDay(today) })} right className="-my-1.5 -mr-1.5 text-ink-2 touch:-my-2.5" />
                  : open ? <MoneyInput value={wish.price} currency={wish.currency} label={w.price} placeholder={w.noPrice} onSave={(v) => patch({ price: v })} right className="-my-1.5 -mr-1.5 touch:-my-2.5" />
                  : <span className={cx(!considering && 'text-ink-3')}>{price}</span>}
              </div>
            </div>
            {open ? <Why wish={wish} onSave={(note) => patch({ note })} /> : why && considering && <p className="truncate text-sm text-ink-2">{why}</p>}
            {considering && <p className="text-pretty text-sm text-ink-3">{reasons(wish)}</p>}
            {wish.status === 'bought' && wish.bought_on && <p className="text-sm text-ink-3">{f.day(wish.bought_on)}</p>}
          </div>
          <Menu items={menu}>
            <IconButton icon={DotsThree} size="sm" weight="bold" label={t.common.more} onClick={(e) => e.stopPropagation()} className="absolute! -right-6.5 top-2 opacity-0 focus-visible:opacity-100 aria-expanded:opacity-100 group-hover/row:opacity-100 max-md:hidden" />
          </Menu>
        </div>
      </ContextMenu>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div {...row} className="overflow-y-clip">
            <Details wish={wish} patch={patch} />
            <div className="-ml-2.5 flex flex-wrap items-center gap-1 pb-4 pl-8 pt-2">
              {considering ? (
                <>
                  <Popover trigger={<Button size="sm" variant="ghost" icon={Check}>{w.buy}</Button>} className="w-68 p-3.5"><Pay wish={wish} onPay={pay} /></Popover>
                  <Button size="sm" variant="ghost" icon={MinusCircle} onClick={letGo}>{w.letGo}</Button>
                </>
              ) : <Button size="sm" variant="ghost" icon={ArrowCounterClockwise} onClick={back}>{w.reconsider}</Button>}
              <Button size="sm" variant="ghost" icon={Trash} onClick={() => remove.mutate(wish)}>{t.common.delete}</Button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

/** The list keeps the expected price; here it can be corrected to the real one. Enter is enough when it is right. */
function Pay({ wish, onPay }: { wish: Wish; onPay: (paid: number | null) => void }) {
  const t = useT()
  const f = useFormat()
  const w = t.wishlist
  const [text, setText] = useState(wish.price === null ? '' : f.number(wish.price, 2))
  const amount = parseNumber(text)
  const wrong = !!text.trim() && (amount === null || amount < 0)
  const submit = (e: FormEvent) => { e.preventDefault(); if (!wrong) onPay(amount) }
  return (
    <form onSubmit={submit}>
      <label className="block text-sm text-ink-2" htmlFor={`paid-${wish.id}`}>{w.howMuch}</label>
      <div className="mt-2 flex items-center gap-2">
        <div className="min-w-0 flex-1"><Input id={`paid-${wish.id}`} autoFocus inputMode="decimal" autoComplete="off" value={text} suffix={sign(wish.currency)} aria-invalid={wrong || undefined} onFocus={(e) => e.target.select()} onChange={(e) => setText(e.target.value)} className="tabular-nums" /></div>
        <Button type="submit" variant="primary" disabled={wrong}>{w.buy}</Button>
      </div>
    </form>
  )
}

function Why({ wish, onSave }: { wish: Wish; onSave: (v: string) => void }) {
  const w = useT().wishlist
  const why = useAutosave(wish.note, onSave)
  return <TextArea plain value={why.draft} onChange={(e) => why.set(e.target.value)} onBlur={why.flush} placeholder={w.why} aria-label={w.why} maxRows={12} className="text-sm text-ink-2 max-md:leading-5.5" />
}

function Details({ wish, patch }: { wish: Wish; patch: (p: WishPatch) => void }) {
  const t = useT()
  const f = useFormat()
  const w = t.wishlist
  const courses = useCourses()
  const projects = useProjects()
  const { data: goals = [] } = useGoals()
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => { box.current?.parentElement?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) }, [])
  const items: ComboItem[] = [
    ...courses.filter((c) => !c.archived || c.id === wish.course_id).map((c) => ({ id: `course_id:${c.id}`, label: c.title, hue: c.color, keywords: [c.code], group: t.nav.courses })),
    ...projects.map((p) => ({ id: `project_id:${p.id}`, label: p.title, hue: p.color, group: t.nav.projects })),
    ...goals.filter((g) => g.status === 'active' || g.id === wish.goal_id).map((g) => ({ id: `goal_id:${g.id}`, label: g.title, group: t.goals.goals })),
  ]
  const chosen = wish.course_id ? `course_id:${wish.course_id}` : wish.project_id ? `project_id:${wish.project_id}` : wish.goal_id ? `goal_id:${wish.goal_id}` : null
  const target = items.find((x) => x.id === chosen)
  const connect = (id: string) => { const [key, value] = id.split(':') as ['course_id' | 'project_id' | 'goal_id', string]; patch({ course_id: null, project_id: null, goal_id: null, ...(id === chosen ? {} : { [key]: value }) }) }
  return (
    <div ref={box} className="flex flex-wrap items-center gap-x-4 pl-8 text-sm">
      <Menu align="start" items={([3, 2, 1] as const).map((n): MenuEntry => ({ type: 'check', label: w.levels[n], checked: wish.need === n, onSelect: () => patch({ need: n }) }))}>
        <PropertyButton aria-label={w.need}>{w.levels[wish.need]}</PropertyButton>
      </Menu>
      <DatePicker value={wish.needed_by} onChange={(d) => patch({ needed_by: d })}>
        <PropertyButton empty={!wish.needed_by}>{wish.needed_by ? w.neededBy(f.day(wish.needed_by)) : w.noDate}</PropertyButton>
      </DatePicker>
      <Combo
        items={items} value={chosen} onPick={connect} placeholder={w.forHint}
        trigger={<PropertyButton empty={!target} data-hue={target?.hue}>{target?.hue && <span className="size-2 shrink-0 rounded-full bg-hue" />}<span className="truncate">{target?.label ?? w.forNothing}</span></PropertyButton>}
      />
      <span className="flex min-w-0 items-center">
        <QuietInput value={wish.url} label={w.link} placeholder={w.linkHint} onSave={(url) => patch({ url })} className="field-sizing-content -ml-2 min-w-30 max-w-70 truncate text-sm!" />
        {wish.url && <a href={wish.url} target="_blank" rel="noopener noreferrer" aria-label={w.openLink} className="grid size-7 shrink-0 place-items-center text-ink-3 hover:text-ink touch:size-10"><ArrowUpRight size={14} /></a>}
      </span>
    </div>
  )
}
