import { Slider as S } from 'radix-ui'
import { cx } from '@/lib/cx'

export function Slider({ value, onChange, onCommit, min, max, step, label, text, className }: { value: number; onChange: (v: number) => void; onCommit?: (v: number) => void; min: number; max: number; step: number; label: string; text?: string; className?: string }) {
  return (
    <S.Root value={[value]} min={min} max={max} step={step} onValueChange={([v]) => v !== undefined && onChange(v)} onValueCommit={([v]) => v !== undefined && onCommit?.(v)} className={cx('relative flex h-8 w-full touch-none select-none items-center touch:h-11', className)}>
      <S.Track className="relative h-1 flex-1 rounded-full bg-line-strong"><S.Range className="absolute h-full rounded-full bg-ink" /></S.Track>
      <S.Thumb aria-label={label} aria-valuetext={text} className="block size-4.5 rounded-full bg-white shadow-[0_0_0_1px_rgb(0_0_0/12%),0_1px_4px_rgb(0_0_0/18%)] transition-transform active:scale-110 touch:size-6" />
    </S.Root>
  )
}
