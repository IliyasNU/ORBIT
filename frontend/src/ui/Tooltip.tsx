import { Tooltip as T } from 'radix-ui'
import type { FocusEvent, ReactNode } from 'react'
import { Kbd } from './Kbd'

export const TooltipProvider = ({ children }: { children: ReactNode }) => (
  <T.Provider delayDuration={450} skipDelayDuration={200}>{children}</T.Provider>
)

// Focus that returns to a button after a menu or dialog closes is no reason to explain the button.
const onlyKeyboard = (e: FocusEvent<HTMLElement>) => { if (!e.target.matches(':focus-visible')) e.preventDefault() }

export function Tooltip({
  label, shortcut, side = 'bottom', children,
}: { label: ReactNode; shortcut?: string; side?: 'top' | 'bottom' | 'left' | 'right'; children: ReactNode }) {
  if (!label) return children
  return (
    <T.Root>
      <T.Trigger asChild onFocus={onlyKeyboard}>{children}</T.Trigger>
      <T.Portal>
        <T.Content
          side={side} sideOffset={6} collisionPadding={8}
          className="pop z-90 flex max-w-72 items-center gap-2 rounded-md bg-ink px-2 py-1 text-xs text-inverse"
        >
          {label}
          {shortcut && <Kbd keys={shortcut} inverse />}
        </T.Content>
      </T.Portal>
    </T.Root>
  )
}
