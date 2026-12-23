import { Tooltip as T } from 'radix-ui'
import type { ReactNode } from 'react'
import { Kbd } from './Kbd'

export const TooltipProvider = ({ children }: { children: ReactNode }) => (
  <T.Provider delayDuration={450} skipDelayDuration={200}>{children}</T.Provider>
)

export function Tooltip({
  label, shortcut, side = 'bottom', children,
}: { label: ReactNode; shortcut?: string; side?: 'top' | 'bottom' | 'left' | 'right'; children: ReactNode }) {
  if (!label) return children
  return (
    <T.Root>
      <T.Trigger asChild>{children}</T.Trigger>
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
