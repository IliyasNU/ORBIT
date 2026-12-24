import { closestCenter, DndContext, MouseSensor, type Modifier, TouchSensor, useSensor, useSensors } from '@dnd-kit/core'
import { SortableContext, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { AnimatePresence } from 'motion/react'
import * as motion from 'motion/react-m'
import type { MouseEvent, ReactNode, TouchEvent } from 'react'
import { cx } from '@/lib/cx'
import { row } from '@/lib/motion'

// The whole row is the handle; controls inside it keep their own behaviour.
const free = (target: EventTarget | null) => !(target as HTMLElement).closest('button,input,textarea,a,[data-nodrag]')
class Mouse extends MouseSensor {
  static activators = [{ eventName: 'onMouseDown' as const, handler: ({ nativeEvent: e }: MouseEvent) => e.button === 0 && free(e.target) }]
}
class Touch extends TouchSensor {
  static activators = [{ eventName: 'onTouchStart' as const, handler: ({ nativeEvent: e }: TouchEvent) => e.touches.length === 1 && free(e.target) }]
}
const vertical: Modifier = ({ transform }) => ({ ...transform, x: 0 })

type Item = { id: string; position: number }

/** Position that puts the row `from` at the place `to`; only this one row has to be saved. */
export function positionAt(rows: Item[], from: number, to: number): number {
  const rest = rows.filter((_, i) => i !== from)
  const before = rest[to - 1]?.position
  const after = rest[to]?.position
  if (before === undefined) return (after ?? 1) - 1
  return after === undefined ? before + 1 : (before + after) / 2
}

export function SortableList<T extends Item>({ items, onMove, children }: { items: T[]; onMove: (id: string, position: number) => void; children: (item: T, index: number) => ReactNode }) {
  const sensors = useSensors(useSensor(Mouse, { activationConstraint: { distance: 6 } }), useSensor(Touch, { activationConstraint: { delay: 260, tolerance: 8 } }))
  return (
    <DndContext
      sensors={sensors} collisionDetection={closestCenter} modifiers={[vertical]}
      onDragEnd={({ active, over }) => {
        const from = items.findIndex((x) => x.id === active.id)
        const to = items.findIndex((x) => x.id === over?.id)
        if (from >= 0 && to >= 0 && from !== to) onMove(items[from]!.id, positionAt(items, from, to))
      }}
    >
      <SortableContext items={items.map((x) => x.id)} strategy={verticalListSortingStrategy}>
        <AnimatePresence initial={false}>
          {items.map((x, i) => (
            <motion.div key={x.id} {...row} className="overflow-y-clip"><Movable id={x.id}>{children(x, i)}</Movable></motion.div>
          ))}
        </AnimatePresence>
      </SortableContext>
    </DndContext>
  )
}

function Movable({ id, children }: { id: string; children: ReactNode }) {
  const { listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id })
  return (
    <div
      ref={setNodeRef} {...listeners} style={{ transform: CSS.Translate.toString(transform), transition }}
      className={cx('relative select-none touch-manipulation', isDragging && 'z-10 [&_[data-row]]:bg-raised [&_[data-row]]:shadow-pop')}
    >
      {children}
    </div>
  )
}
