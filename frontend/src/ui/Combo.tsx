import { Check, type Icon } from '@phosphor-icons/react'
import { Command } from 'cmdk'
import { type ReactNode, useState } from 'react'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { Popover } from './Popover'

export type ComboItem = { id: string; label: string; hue?: string; icon?: Icon; hint?: ReactNode; keywords?: string[]; group?: string }

/** Searchable list in a popover. With `multiple`, it stays open while picking. */
export function Combo({
  trigger, items, value, onPick, placeholder, multiple, create, align = 'start', footer, side,
}: {
  trigger: ReactNode; items: ComboItem[]; value?: string | string[] | null; onPick: (id: string) => void; placeholder?: string; multiple?: boolean
  create?: { label: (text: string) => string; onCreate: (text: string) => void }; align?: 'start' | 'end'; footer?: ReactNode; side?: 'top' | 'bottom' | 'left' | 'right'
}) {
  const t = useT()
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const chosen = new Set(Array.isArray(value) ? value : value ? [value] : [])
  const groups = [...new Set(items.map((i) => i.group ?? ''))]
  const pick = (id: string) => { onPick(id); if (!multiple) setOpen(false) }
  const exact = items.some((i) => i.label.toLowerCase() === text.trim().toLowerCase())
  return (
    <Popover trigger={trigger} open={open} onOpenChange={(o) => { setOpen(o); if (o) setText('') }} align={align} side={side} className="w-72 overflow-hidden p-0">
      <Command loop className="flex max-h-80 flex-col" filter={(id, search, keywords) => match(search, [id, ...(keywords ?? [])])}>
        <Command.Input autoFocus={!matchMedia('(hover: none)').matches} value={text} onValueChange={setText} placeholder={placeholder ?? t.common.search} className="h-10 shrink-0 border-b border-line bg-transparent px-3 outline-none" />
        <Command.List className="scroll-area min-h-0 p-1">
          {!create && <Command.Empty className="px-2 py-4 text-center text-sm text-ink-3">{t.tasks.noOptions}</Command.Empty>}
          {groups.map((g) => (
            <Command.Group key={g} heading={g || undefined} className="**:[[cmdk-group-heading]]:px-2 **:[[cmdk-group-heading]]:pb-1 **:[[cmdk-group-heading]]:pt-2 **:[[cmdk-group-heading]]:text-xs **:[[cmdk-group-heading]]:text-ink-3">
              {items.filter((i) => (i.group ?? '') === g).map((i) => (
                <Command.Item key={i.id} value={i.id} keywords={[i.label, ...(i.keywords ?? [])]} onSelect={() => pick(i.id)} className="flex min-h-8 items-center gap-2 rounded-md px-2 py-1 data-[selected=true]:bg-hover touch:min-h-11">
                  {i.hue && <span data-hue={i.hue} className="mx-0.5 size-2 shrink-0 rounded-full bg-hue" />}
                  {i.icon && <i.icon size={16} className="shrink-0 text-ink-3" />}
                  <span className="min-w-0 flex-1 truncate">{i.label}</span>
                  {i.hint && <span className="shrink-0 text-sm text-ink-3">{i.hint}</span>}
                  {chosen.has(i.id) && <Check size={14} weight="bold" className="shrink-0" />}
                </Command.Item>
              ))}
            </Command.Group>
          ))}
          {create && text.trim() && !exact && (
            <Command.Item forceMount value={`create ${text}`} keywords={[text]} onSelect={() => { create.onCreate(text.trim()); setText(''); if (!multiple) setOpen(false) }} className="flex min-h-8 items-center rounded-md px-2 data-[selected=true]:bg-hover">
              <span className="truncate">{create.label(text.trim())}</span>
            </Command.Item>
          )}
        </Command.List>
        {footer && <div className="border-t border-line p-1">{footer}</div>}
      </Command>
    </Popover>
  )
}

/** Words may appear in any order; matches at the start of a word rank higher. */
export function match(search: string, texts: string[]): number {
  const words = search.toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return 1
  const hay = texts.join(' ').toLowerCase().replace(/ё/g, 'е')
  let score = 1
  for (const w of words) {
    const at = hay.indexOf(w.replace(/ё/g, 'е'))
    if (at < 0) return 0
    if (at > 0 && /[\p{L}\p{N}]/u.test(hay[at - 1]!)) score *= 0.6
  }
  return score
}

export const PropertyButton = ({ children, className, empty, ...rest }: React.ComponentProps<'button'> & { empty?: boolean }) => (
  <button type="button" className={cx('-ml-2 flex min-h-8 min-w-0 max-w-full items-center gap-2 rounded-md px-2 text-left transition-colors hover:bg-hover aria-expanded:bg-active touch:min-h-10', empty && 'text-ink-4', className)} {...rest}>
    {children}
  </button>
)
