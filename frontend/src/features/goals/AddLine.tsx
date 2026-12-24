import { ArrowElbowDownLeft } from '@phosphor-icons/react'
import { type RefObject, useState } from 'react'
import { cx } from '@/lib/cx'

/** The last line of a list: write a title, press Enter. */
export function AddLine({ label, size, onAdd, inputRef }: { label: string; size: number; onAdd: (title: string) => void; inputRef?: RefObject<HTMLInputElement | null> }) {
  const [text, setText] = useState('')
  const [focused, setFocused] = useState(false)
  return (
    <div className="flex min-h-10 items-center gap-3.5 touch:min-h-11">
      <span style={{ width: size, height: size }} className="grid shrink-0 place-items-center"><span className={cx('size-[calc(100%-3px)] rounded-full border-[1.5px] border-dashed transition-colors', focused ? 'border-ink-3' : 'border-ink-4')} /></span>
      <input
        ref={inputRef} value={text} placeholder={label} aria-label={label} maxLength={160} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)} onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.nativeEvent.isComposing && text.trim()) { e.preventDefault(); onAdd(text.trim()); setText('') }
          if (e.key === 'Escape') { setText(''); e.currentTarget.blur() }
        }}
        className="h-10 min-w-0 flex-1 bg-transparent touch:h-11"
      />
      {text && <button type="button" tabIndex={-1} aria-label={label} onClick={() => { onAdd(text.trim()); setText('') }} className="grid size-8 shrink-0 place-items-center text-ink-4 hover:text-ink touch:size-10"><ArrowElbowDownLeft size={15} /></button>}
    </div>
  )
}
