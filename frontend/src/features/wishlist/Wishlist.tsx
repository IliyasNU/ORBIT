import { CaretRight } from '@phosphor-icons/react'
import { AnimatePresence } from 'motion/react'
import * as motion from 'motion/react-m'
import { type ReactNode, useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import { type Need, useAddWish, useHaveNeed, useWishlist, type Wish } from '@/api/wishlist'
import { Page, PageTitle } from '@/app/Page'
import { useContextOf } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { toDate, useFormat } from '@/lib/format'
import { row } from '@/lib/motion'
import { useToday } from '@/lib/now'
import { Button, Empty, errorText, Skeleton, toast } from '@/ui'
import { AddWish } from './AddWish'
import { Budget, BudgetSettings } from './Budget'
import { WishRow } from './WishRow'

type Verdict = Wish['advice']['verdict']
const ORDER: Verdict[] = ['buy', 'consider', 'none', 'wait']

export default function Wishlist() {
  const t = useT()
  const w = t.wishlist
  const { data, isError, error, refetch } = useWishlist()
  const [params, setParams] = useSearchParams()
  const open = params.get('item')
  const [look, setLook] = useState<Wish | null>(null)
  const [lit, setLit] = useState<string | null>(null)
  // While a wish is being edited it stays where it is, even when a new price has changed the advice.
  const [held, setHeld] = useState<{ id: string; verdict: Verdict } | null>(null)
  const place = (x: Wish) => (held?.id === x.id ? held.verdict : x.advice.verdict)
  const show = useCallback((x: Wish, verdict: Verdict) => (on: boolean) => {
    setHeld(on ? { id: x.id, verdict } : null)
    setParams((p) => { const next = new URLSearchParams(p); if (on) next.set('item', x.id); else next.delete('item'); return next }, { replace: true, preventScrollReset: true })
  }, [setParams])
  const loaded = !!data
  const point = useCallback((id: string) => {
    setLit(id)
    requestAnimationFrame(() => document.querySelector(`[data-wish="${CSS.escape(id)}"]`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }))
    setTimeout(() => setLit((x) => (x === id ? null : x)), 1100)
  }, [])
  // Arriving from search or a link: the wish is already open, it only has to be in sight.
  // biome-ignore lint: only on arrival
  useEffect(() => { if (loaded && open) document.querySelector(`[data-wish="${CSS.escape(open)}"]`)?.scrollIntoView({ block: 'center' }) }, [loaded])

  if (isError && !data) return <Page name={w.title}><Empty title={errorText(error)}><Button onClick={() => void refetch()}>{t.common.retry}</Button></Empty></Page>
  const items = data?.items ?? []
  const active = items.filter((x) => x.status === 'considering')
  const past = (status: Wish['status']) => items.filter((x) => x.status === status).sort((a, b) => (b.bought_on ?? '').localeCompare(a.bought_on ?? ''))
  const one = (x: Wish, verdict: Verdict = 'none') => <WishRow wish={x} open={open === x.id} lit={lit === x.id} onOpen={show(x, verdict)} onLook={setLook} />
  return (
    <Page name={w.title} actions={data && <BudgetSettings currency={data.budget.currency} />}>
      <PageTitle>{w.title}</PageTitle>
      {!data ? <Loading /> : (
        <>
          <Budget data={data} look={look} />
          <AddWish currency={data.budget.currency} known={items.map((x) => x.id)} onAdded={point} />
          <Needs needs={data.needs} known={items.map((x) => x.id)} onAdded={point} />
          {!active.length && !data.needs.length && <div className="mt-6 max-w-120"><p className="font-medium">{w.empty}</p><p className="mt-0.5 text-ink-2">{w.emptyText}</p></div>}
          {ORDER.map((v) => <Group key={v} title={w.groups[v]} items={active.filter((x) => place(x) === v)}>{(x) => one(x, v)}</Group>)}
          <div className="mt-7">
            {(['bought', 'dropped'] as const).map((s) => <Fold key={s} label={w[s]} items={past(s)} forced={past(s).some((x) => x.id === open)}>{(x) => one(x)}</Fold>)}
          </div>
        </>
      )}
    </Page>
  )
}

/** A heading that comes and goes together with its rows. */
function Group({ title, items, children }: { title: string; items: Wish[]; children: (x: Wish) => ReactNode }) {
  return (
    <AnimatePresence initial={false}>
      {items.length > 0 && (
        <motion.section {...row} className="overflow-y-clip [overflow-clip-margin:8px]">
          <div className={cx(title ? 'pt-7' : 'pt-3')}>{title && <h2 className="text-section mb-0.5">{title}</h2>}<Rows items={items}>{children}</Rows></div>
        </motion.section>
      )}
    </AnimatePresence>
  )
}

const Rows = ({ items, children }: { items: Wish[]; children: (x: Wish) => ReactNode }) => (
  <AnimatePresence initial={false}>{items.map((x) => <motion.div key={x.id} {...row}>{children(x)}</motion.div>)}</AnimatePresence>
)

function Fold({ label, items, forced, children }: { label: string; items: Wish[]; forced: boolean; children: (x: Wish) => ReactNode }) {
  const [open, setOpen] = useState(forced)
  useEffect(() => { if (forced) setOpen(true) }, [forced])
  if (!items.length) return null
  return (
    <div>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex h-8 items-center gap-1.5 text-sm text-ink-3 hover:text-ink touch:h-11">
        <CaretRight size={11} weight="bold" className={cx('transition-transform', open && 'rotate-90')} />{label} · {items.length}
      </button>
      <AnimatePresence initial={false}>{open && <motion.div {...row} className="overflow-y-clip [overflow-clip-margin:8px]"><Rows items={items}>{children}</Rows></motion.div>}</AnimatePresence>
    </div>
  )
}

const FEW = 3

/** Books the courses ask for. Dashed, because the workspace suggests them and nobody has decided yet. */
function Needs({ needs: raw, known, onAdded }: { needs: Need[]; known: string[]; onAdded: (id: string) => void }) {
  const t = useT()
  const f = useFormat()
  const w = t.wishlist
  const today = useToday()
  const contextOf = useContextOf()
  const add = useAddWish()
  const have = useHaveNeed()
  const [all, setAll] = useState(false)
  // The server promises no order, and rows must not change places after every answer.
  const needs = useMemo(() => [...raw].sort((a, b) => a.title.localeCompare(b.title)), [raw])
  const shown = all || needs.length <= FEW + 1 ? needs : needs.slice(0, FEW)
  const want = (x: Need) => add.mutate(
    { title: x.title, need: 3, course_id: x.course_id, material_id: x.material_id, needed_by: x.needed_by },
    { onSuccess: (out) => { const made = out.items.find((i) => !known.includes(i.id)); if (made) onAdded(made.id) } },
  )
  const own = (x: Need) => { have.mutate({ need: x, have: true }); toast.undo(w.haveToast, () => have.mutate({ need: x, have: false }), x.title) }
  return (
    <AnimatePresence initial={false}>
      {needs.length > 0 && (
        <motion.section key="needs" {...row} className="overflow-y-clip [overflow-clip-margin:8px]">
          <h2 className="text-section mb-0.5 pt-7">{w.needs}</h2>
          <AnimatePresence initial={false}>
            {shown.map((x) => {
              const course = contextOf(x)
              const facts = [course?.title, x.needed_by && (toDate(x.needed_by) <= today ? w.reasons.needed_now : w.reasons.needed_by(f.day(x.needed_by)))].filter(Boolean).join(' · ')
              return (
                <motion.div key={x.material_id} {...row} className="overflow-y-clip">
                  <div data-hue={course?.hue} className="flex items-start gap-3 py-2.5 max-sm:flex-wrap">
                    <span className="mt-px grid size-5 shrink-0 place-items-center"><span className="size-4 rounded-full border-[1.5px] border-dashed border-(--hue,var(--ink-4))" /></span>
                    <div className="min-w-0 flex-1 max-sm:basis-[calc(100%-32px)]"><p className="text-pretty font-medium">{x.title}</p><p className="text-pretty text-sm text-ink-3">{facts}</p></div>
                    <div className="flex shrink-0 gap-1 sm:-mr-2.5 sm:mt-1 max-sm:pl-8">
                      <Button size="sm" className="sm:order-2 sm:mr-2.5" busy={add.isPending && add.variables?.material_id === x.material_id} onClick={() => want(x)}>{t.common.add}</Button>
                      <Button size="sm" variant="ghost" onClick={() => own(x)}>{w.have}</Button>
                    </div>
                  </div>
                </motion.div>
              )
            })}
          </AnimatePresence>
          {shown.length < needs.length && <button type="button" onClick={() => setAll(true)} className="flex h-8 items-center pl-8 text-sm text-ink-3 hover:text-ink touch:h-11">{w.more(needs.length - shown.length)}</button>}
        </motion.section>
      )}
    </AnimatePresence>
  )
}

function Loading() {
  return (
    <div aria-busy="true">
      <div className="mt-1 flex min-h-8 items-center justify-between"><Skeleton className="h-3.5 w-64" /><Skeleton className="h-3.5 w-32" /></div>
      <Skeleton className="mt-1 h-1.5" />
      <div className="mt-5 flex min-h-11 items-center border-b border-line"><Skeleton className="h-3.5 w-48" /></div>
      {[2, 3].map((n) => (
        <div key={n} className="pt-7">
          <Skeleton className="mb-1.5 h-4 w-28" />
          {Array.from({ length: n }, (_, i) => <div key={i} className="flex items-start gap-3 py-2.5"><Skeleton className="size-5 rounded-full" /><div className="flex-1 space-y-2 pt-1"><div className="skeleton h-3" style={{ width: `${44 - i * 7}%` }} /><div className="skeleton h-2.5" style={{ width: `${62 - i * 9}%` }} /></div><Skeleton className="mt-1 h-3 w-16" /></div>)}
        </div>
      ))}
    </div>
  )
}
