import { CaretRight, Check, type Icon } from '@phosphor-icons/react'
import { ContextMenu as C, DropdownMenu as D } from 'radix-ui'
import { type ReactNode, useRef } from 'react'
import { cx } from '@/lib/cx'
import { Kbd } from './Kbd'

/** One description of a menu, rendered as a dropdown or as a context menu. */
export type MenuItem =
  | { type?: 'item'; label: ReactNode; icon?: Icon; shortcut?: string; danger?: boolean; disabled?: boolean; hint?: ReactNode; onSelect: () => void }
  | { type: 'check'; label: ReactNode; checked: boolean; onSelect: () => void; hue?: string; icon?: Icon; keepOpen?: boolean }
  | { type: 'sub'; label: ReactNode; icon?: Icon; items: MenuEntry[]; hint?: ReactNode }
  | { type: 'label'; label: ReactNode }
  | { type: 'separator' }
export type MenuEntry = MenuItem | false | null | undefined

export const surface =
  'pop z-80 min-w-44 max-w-80 overflow-y-auto rounded-xl bg-raised p-1 text-base shadow-pop outline-none max-h-(--radix-popper-available-height)'
export const itemClass =
  'flex min-h-8 w-full select-none items-center gap-2 rounded-md px-2 py-1 outline-none data-highlighted:bg-hover data-disabled:pointer-events-none data-disabled:opacity-40 touch:min-h-11'

type Kit = typeof D | typeof C

function render(K: Kit, items: MenuEntry[]): ReactNode {
  return items.map((it, i) => {
    if (!it) return null
    const key = `${it.type ?? 'item'}-${i}`
    if (it.type === 'separator') return <K.Separator key={key} className="mx-2 my-1 h-px bg-line" />
    if (it.type === 'label') return <K.Label key={key} className="px-2 pb-1 pt-1.5 text-xs text-ink-3">{it.label}</K.Label>
    if (it.type === 'sub') {
      return (
        <K.Sub key={key}>
          <K.SubTrigger className={cx(itemClass, 'data-[state=open]:bg-hover')}>
            {it.icon && <it.icon size={16} className="text-ink-3" />}
            <span className="min-w-0 flex-1 truncate">{it.label}</span>
            {it.hint && <span className="text-sm text-ink-3">{it.hint}</span>}
            <CaretRight size={12} className="text-ink-4" />
          </K.SubTrigger>
          <K.Portal>
            <K.SubContent className={surface} sideOffset={4} collisionPadding={8}>{render(K, it.items)}</K.SubContent>
          </K.Portal>
        </K.Sub>
      )
    }
    if (it.type === 'check') {
      return (
        <K.Item
          key={key} className={itemClass}
          onSelect={(e: Event) => { if (it.keepOpen) e.preventDefault(); it.onSelect() }}
        >
          {it.hue && <span data-hue={it.hue} className="size-2.5 shrink-0 rounded-full bg-hue" />}
          {it.icon && <it.icon size={16} className="text-ink-3" />}
          <span className="min-w-0 flex-1 truncate">{it.label}</span>
          {it.checked && <Check size={14} weight="bold" />}
        </K.Item>
      )
    }
    return (
      <K.Item
        key={key} disabled={it.disabled} onSelect={it.onSelect}
        className={cx(itemClass, it.danger && 'data-highlighted:bg-danger-soft data-highlighted:text-danger')}
      >
        {it.icon && <it.icon size={16} className={it.danger ? undefined : 'text-ink-3'} />}
        <span className="min-w-0 flex-1 truncate">{it.label}</span>
        {it.hint && <span className="text-sm text-ink-3">{it.hint}</span>}
        {it.shortcut && <Kbd keys={it.shortcut} />}
      </K.Item>
    )
  })
}

export function Menu({
  items, children, align = 'end', side = 'bottom', open, onOpenChange, className,
}: {
  items: MenuEntry[]; children: ReactNode; align?: 'start' | 'center' | 'end'; side?: 'top' | 'bottom' | 'left' | 'right'
  open?: boolean; onOpenChange?: (o: boolean) => void; className?: string
}) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange} modal={false}>
      <D.Trigger asChild>{children}</D.Trigger>
      <D.Portal>
        <D.Content align={align} side={side} sideOffset={4} collisionPadding={8} className={cx(surface, className)} onClick={(e) => e.stopPropagation()}>
          {render(D, items)}
        </D.Content>
      </D.Portal>
    </D.Root>
  )
}

export function ContextMenu({ items, children, disabled, onOpenChange }: { items: MenuEntry[]; children: ReactNode; disabled?: boolean; onOpenChange?: (o: boolean) => void }) {
  // What it belonged to may be gone while the menu still fades out. It leaves as it was, not as an empty frame.
  const last = useRef(items)
  if (!disabled) last.current = items
  return (
    <C.Root modal={false} onOpenChange={onOpenChange}>
      <C.Trigger asChild disabled={disabled}>{children}</C.Trigger>
      <C.Portal>
        <C.Content collisionPadding={8} className={surface} onClick={(e) => e.stopPropagation()}>{render(C, last.current)}</C.Content>
      </C.Portal>
    </C.Root>
  )
}
