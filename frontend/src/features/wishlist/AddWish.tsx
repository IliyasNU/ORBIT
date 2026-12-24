import { ArrowElbowDownLeft, Plus } from '@phosphor-icons/react'
import { useRef, useState } from 'react'
import { useAddWish } from '@/api/wishlist'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useMoney } from './money'
import { parseWish } from './parse'

/** One line: what and for how much. What was understood is shown before Enter, not after. */
export function AddWish({ currency, known, onAdded }: { currency: string; known: string[]; onAdded: (id: string) => void }) {
  const t = useT()
  const money = useMoney()
  const w = t.wishlist
  const add = useAddWish()
  const input = useRef<HTMLInputElement>(null)
  const [text, setText] = useState('')
  const [focused, setFocused] = useState(false)
  const wish = parseWish(text, currency)
  const host = wish.url && wish.url.replace(/^https?:\/\/(www\.)?/, '').split('/')[0]
  const submit = () => {
    if (!wish.title) return
    const before = text
    setText('')
    add.mutate({ title: wish.title, price: wish.price, url: wish.url, ...(wish.currency ? { currency: wish.currency } : {}) }, { onSuccess: (out) => { const made = out.items.find((x) => !known.includes(x.id)); if (made) onAdded(made.id) }, onError: () => setText(before) })
    input.current?.focus()
  }
  return (
    <div className={cx('mt-5 flex min-h-11 items-center gap-3 border-b transition-colors', focused ? 'border-line-strong' : 'border-line')}>
      <Plus size={18} className={cx('shrink-0 transition-colors', focused ? 'text-ink' : 'text-ink-4')} />
      <input
        ref={input} value={text} placeholder={w.addHint} aria-label={w.add} maxLength={400} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)} onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); submit() } if (e.key === 'Escape') { setText(''); e.currentTarget.blur() } }}
        className="h-11 min-w-0 flex-1 bg-transparent"
      />
      {text.trim() && (
        <>
          <span className="flex shrink-0 items-center gap-2 text-sm text-ink-3 tabular-nums" aria-live="polite">
            {host && <span className="max-w-32 truncate max-sm:hidden">{host}</span>}
            {wish.price !== null && <span className="font-medium text-ink">{money(wish.price, wish.currency ?? currency)}</span>}
          </span>
          <button type="button" tabIndex={-1} aria-label={t.common.add} onPointerDown={(e) => e.preventDefault()} onClick={submit} className="-mr-2 grid size-8 shrink-0 place-items-center text-ink-3 hover:text-ink touch:size-10"><ArrowElbowDownLeft size={15} /></button>
        </>
      )}
    </div>
  )
}
