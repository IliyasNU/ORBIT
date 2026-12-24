import type { ComponentsContext } from '@blocknote/react'
import { DotsSixVertical, Plus } from '@phosphor-icons/react'
import { DropdownMenu as D } from 'radix-ui'
import { type ComponentProps, type ComponentType, type ContextType, createContext, type ReactNode, useContext, useState } from 'react'
import { cx } from '@/lib/cx'
import { itemClass, surface } from '@/ui'

/**
 * The editor draws the handles and menus of tables through these parts. Everything else it could show has a
 * version of its own next to this file, so no other component library is needed.
 */
type Kit = NonNullable<ContextType<typeof ComponentsContext>>
type Props<T> = T extends ComponentType<infer P> ? P : never
type MenuParts = Kit['Generic']['Menu']

const Open = createContext<(open: boolean) => void>(() => {})

function Root({ sub, onOpenChange, children }: Props<MenuParts['Root']>) {
  const [open, setOpen] = useState(false)
  const change = (o: boolean) => { setOpen(o); onOpenChange?.(o) }
  if (sub) return <D.Sub>{children}</D.Sub>
  return <Open.Provider value={change}><D.Root open={open} onOpenChange={change} modal={false}>{children}</D.Root></Open.Provider>
}

/** Opens on click and not on press, because the same handle can be dragged. */
function Trigger({ sub, children }: Props<MenuParts['Trigger']>) {
  const open = useContext(Open)
  if (sub) return <D.SubTrigger className={cx(itemClass, 'data-[state=open]:bg-hover')}>{children}</D.SubTrigger>
  return (
    // biome-ignore lint: the element inside is the button
    <span className="relative block" onClick={() => open(true)}>
      {children}
      <D.Trigger asChild><span className="pointer-events-none absolute inset-0" /></D.Trigger>
    </span>
  )
}

function Dropdown({ sub, children }: Props<MenuParts['Dropdown']>) {
  const Content = sub ? D.SubContent : D.Content
  return <D.Portal><Content sideOffset={6} collisionPadding={8} className={surface} onClick={(e) => e.stopPropagation()}>{children}</Content></D.Portal>
}

const Item = ({ icon, disabled, onClick, subTrigger, children }: Props<MenuParts['Item']>) =>
  subTrigger ? <span className="flex min-w-0 flex-1 items-center gap-2">{icon}{children}</span> : <D.Item disabled={disabled} onSelect={() => onClick?.()} className={itemClass}>{icon}{children}</D.Item>

function Handle(props: ComponentProps<'div'> & { label?: string }) {
  const { className, children: _, label, ...rest } = props
  return (
    <div role="button" aria-label={label} {...rest} className={cx(className, 'grid h-4.5 w-3 cursor-grab place-items-center rounded-sm bg-raised text-ink-4 shadow-lift hover:text-ink active:cursor-grabbing')}>
      <DotsSixVertical size={11} weight="bold" />
    </div>
  )
}

const Extend = ({ className, onClick, onMouseDown }: Props<Kit['TableHandle']['ExtendButton']>) => (
  <button type="button" tabIndex={-1} aria-hidden onClick={onClick} onMouseDown={onMouseDown} className={cx(className, 'grid size-full place-items-center rounded-md text-ink-4 transition-colors hover:bg-hover hover:text-ink')}><Plus size={12} /></button>
)

const Pass = ({ children }: { children?: ReactNode }) => <>{children}</>
const None = () => null

export const kit = {
  TableHandle: { Root: Handle, ExtendButton: Extend },
  Generic: {
    Menu: { Root, Trigger, Dropdown, Item, Divider: () => <D.Separator className="mx-2 my-1 h-px bg-line" />, Label: ({ children }: { children?: ReactNode }) => <D.Label className="px-2 pb-1 pt-1.5 text-xs text-ink-3">{children}</D.Label>, Button: None },
    Popover: { Root: Pass, Trigger: Pass, Content: None },
    Toolbar: { Root: Pass, Button: None, Select: None }, Form: { Root: Pass, TextInput: None }, Badge: { Root: None, Group: Pass }, Timestamp: None,
  },
  FormattingToolbar: { Root: Pass, Button: None, Select: None }, LinkToolbar: { Root: Pass, Button: None, Select: None },
  SideMenu: { Root: Pass, Button: None }, SuggestionMenu: { Root: Pass, EmptyItem: Pass, Item: None, Label: Pass, Loader: None },
} as unknown as Kit
