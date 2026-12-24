import { SlidersHorizontal } from '@phosphor-icons/react'
import { useState } from 'react'
import { refreshWishlist, type Wish } from '@/api/wishlist'
import type { Wishlist } from '@/api/types'
import { savePrefs, usePrefs } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import { Field, IconButton, Popover, Select, Switch, toast } from '@/ui'
import { MoneyInput } from './MoneyInput'
import { useMoney } from './money'

const CURRENCIES = ['KZT', 'RUB', 'USD', 'EUR', 'GBP', 'UZS', 'KGS', 'TRY', 'CNY']
const PAUSES = [0, 3, 7, 14, 30]

function save(budget: { monthly?: number; currency?: string; cool_off_days?: number; suggestions?: boolean }) {
  savePrefs({ budget }).then(refreshWishlist, toast.error)
}

/** The month in one line. While a wish is under the pointer, the bar shows with dashes what it would take. */
export function Budget({ data, look }: { data: Wishlist; look: Wish | null }) {
  const t = useT()
  const f = useFormat()
  const w = t.wishlist
  const today = useToday()
  const { currency, monthly, spent } = data.budget
  const [asking, setAsking] = useState(false)
  const month = f.month(today).replace(/\s*\d+$/, '')
  const say = useMoney()
  const money = (x: number) => say(x, currency)
  const left = monthly - spent
  const cost = look && look.status === 'considering' && look.price !== null && look.currency === currency ? look.price : 0
  const share = (x: number) => `${Math.min(100, Math.max(0, (100 * x) / monthly))}%`
  if (!monthly) {
    return (
      <p className="mt-1 flex min-h-8 flex-wrap items-center text-ink-2 touch:min-h-10">
        {spent > 0 && <span className="mr-2">{w.spentOnly(month, money(spent))}</span>}
        {asking ? <><span>{w.budget}</span><MoneyInput autoFocus value={null} currency={currency} label={w.budget} placeholder={money(50000)} onSave={(v) => v && save({ monthly: v })} onDone={() => setAsking(false)} className="ml-1" /></>
          : <button type="button" onClick={() => setAsking(true)} className="text-ink-3 underline decoration-line-strong underline-offset-4 hover:text-ink touch:min-h-10">{w.setBudget}</button>}
      </p>
    )
  }
  const after = left - cost
  return (
    <div className="mt-1">
      <div className="flex min-h-8 flex-wrap items-center justify-between gap-x-4 text-ink-2 touch:min-h-10">
        <p className="flex items-baseline"><span className="max-sm:hidden">{w.spent(month, money(spent))}</span><span className="sm:hidden">{w.spentShort(month, money(spent))}</span><MoneyInput value={monthly} currency={currency} label={w.budget} onSave={(v) => save({ monthly: v ?? 0 })} className="-ml-0.5" /></p>
        <p className={cx('tabular-nums transition-colors', cost > 0 && 'text-ink')}>{cost > 0 ? (after < 0 ? w.wouldMiss(money(-after)) : w.wouldLeave(money(after))) : left < 0 ? w.over(money(-left)) : w.left(money(left))}</p>
      </div>
      <div className="relative mt-1 h-1.5 overflow-hidden rounded-full bg-active" aria-hidden>
        <span className="absolute inset-y-0 left-0 rounded-full bg-ink transition-[width] duration-300" style={{ width: share(spent) }} />
        <span className={cx('absolute inset-y-0 transition-opacity duration-150', cost ? 'opacity-100' : 'opacity-0')} style={{ left: `calc(${share(spent)} + 2px)`, width: `min(${share(cost)}, calc(100% - ${share(spent)} - 2px))`, background: 'repeating-linear-gradient(90deg, var(--ink-3) 0 5px, transparent 5px 8px)' }} />
      </div>
    </div>
  )
}

export function BudgetSettings({ currency }: { currency?: string }) {
  const t = useT()
  const w = t.wishlist
  const { budget } = usePrefs()
  if (!budget) return null
  const pause = PAUSES.includes(budget.cool_off_days) ? PAUSES : [...PAUSES, budget.cool_off_days].sort((a, b) => a - b)
  const names = new Intl.DisplayNames([t.common.today === 'Today' ? 'en' : 'ru'], { type: 'currency' })
  return (
    <Popover align="end" className="flex w-96 max-w-[calc(100vw-20px)] flex-col gap-1.5 px-4 py-3" trigger={<IconButton icon={SlidersHorizontal} label={w.settings} />}>
      <Field inline label={w.budget}><MoneyInput value={budget.monthly || null} currency={currency ?? budget.currency} label={w.budget} placeholder={w.noBudget} onSave={(v) => save({ monthly: v ?? 0 })} right className="-mr-1.5" /></Field>
      <Field inline label={w.currency}><Select label={w.currency} quiet value={budget.currency} onChange={(v) => save({ currency: v })} options={[...new Set([budget.currency, ...CURRENCIES])].map((x) => ({ value: x, label: x, text: names.of(x), hint: names.of(x) }))} className="-mr-2" /></Field>
      <Field inline label={w.pause} hint={w.pauseHint}><Select label={w.pause} quiet value={String(budget.cool_off_days)} onChange={(v) => save({ cool_off_days: Number(v) })} options={pause.map((x) => ({ value: String(x), label: w.days(x) }))} className="-mr-2" /></Field>
      <Field inline label={w.advice} hint={w.adviceHint}><Switch checked={budget.suggestions} onChange={(suggestions) => save({ suggestions })} label={w.advice} /></Field>
    </Popover>
  )
}
