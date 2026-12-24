import { SideMenuExtension, SuggestionMenu } from '@blocknote/core/extensions'
import { useBlockNoteEditor, useExtension, useExtensionState } from '@blocknote/react'
import { ArrowDown, ArrowUp, CheckCircle, CopySimple, DotsSixVertical, PaintBrush, Plus, TextT, Trash } from '@phosphor-icons/react'
import { createContext, type ReactNode, useCallback, useContext, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { Menu, type MenuEntry, Tooltip } from '@/ui'
import { COLORS, kindOfBlock, KINDS, turnInto } from './kinds'
import { type AnyEditor, canBeTask, useMakeTasks } from './scope'

type Block = { id: string; type: string; props: Record<string, unknown>; content?: unknown; children: Block[] }
const MenuContext = createContext<(ids: string[], x: number, y: number) => void>(() => {})
/** Opens the menu of one or several blocks at a point of the window. */
export const useBlockMenu = () => useContext(MenuContext)

/** Blocks an action applies to: the whole selection when the block is a part of it. */
export function blocksAt(editor: AnyEditor, id?: string): string[] {
  const chosen = editor.getSelection()?.blocks.map((b: Block) => b.id) ?? []
  const own = id ?? editor.getTextCursorPosition().block.id
  return chosen.includes(own) ? chosen : [own]
}

const bare = ({ type, props, content, children }: Block): object => ({ type, props, content, children: children.map(bare) })

export function BlockMenuProvider({ editor, children }: { editor: AnyEditor; children: ReactNode }) {
  const t = useT()
  const makeTasks = useMakeTasks(editor)
  const [at, setAt] = useState<{ ids: string[]; x: number; y: number } | null>(null)
  const side = editor.getExtension(SideMenuExtension)
  const open = useCallback((ids: string[], x: number, y: number) => { side?.freezeMenu(); setAt({ ids, x, y }) }, [side])
  const close = () => {
    setAt(null)
    side?.unfreezeMenu()
    // The menu lets the focus go only after it has faded out; then writing continues where it was.
    setTimeout(() => { if (document.activeElement === document.body) editor.focus() }, 130)
  }

  const blocks = (at?.ids ?? []).map((id) => editor.getBlock(id) as Block | undefined).filter((b) => !!b)
  const texts = blocks.filter((b) => kindOfBlock(b.type, b.props.level))
  const kind = texts[0] && kindOfBlock(texts[0].type, texts[0].props.level)
  const ids = blocks.map((b) => b.id)
  const paint = (props: Record<string, string>) => editor.transact(() => { for (const b of texts) editor.updateBlock(b.id, { props }) })
  const writable = texts.filter(canBeTask)
  const [textColor, background] = [texts[0]?.props.textColor ?? 'default', texts[0]?.props.backgroundColor ?? 'default']

  const items: MenuEntry[] = !blocks.length ? [] : [
    blocks.length > 1 && { type: 'label', label: t.pages.blocks(blocks.length) },
    writable.length > 0 && { icon: CheckCircle, label: writable.length > 1 ? t.pages.makeTasks : t.pages.makeTask, onSelect: () => void makeTasks(writable.map((b) => b.id)) },
    texts.length > 0 && { type: 'sub', icon: TextT, label: t.pages.turnInto, items: KINDS.map((k) => ({ type: 'check', icon: k.icon, label: t.pages.kinds[k.key], checked: texts.length === 1 && kind === k, onSelect: () => turnInto(editor, ids, k) })) },
    texts.length > 0 && texts[0]!.type !== 'codeBlock' && {
      type: 'sub', icon: PaintBrush, label: t.common.color, items: [
        { type: 'label', label: t.pages.textColor }, { type: 'check', label: t.pages.usual, checked: textColor === 'default', onSelect: () => paint({ textColor: 'default' }) },
        ...COLORS.map(([name, hue]): MenuEntry => ({ type: 'check', hue, label: t.hues[hue], checked: textColor === name, onSelect: () => paint({ textColor: name }) })),
        { type: 'separator' },
        { type: 'label', label: t.pages.background }, { type: 'check', label: t.pages.noBackground, checked: background === 'default', onSelect: () => paint({ backgroundColor: 'default' }) },
        ...COLORS.map(([name, hue]): MenuEntry => ({ type: 'check', hue, label: t.hues[hue], checked: background === name, onSelect: () => paint({ backgroundColor: name }) })),
      ],
    },
    texts.length > 0 && { type: 'separator' },
    { icon: CopySimple, label: t.common.duplicate, onSelect: () => editor.insertBlocks(blocks.map(bare) as never, ids[ids.length - 1]!, 'after') },
    blocks.length === 1 && { icon: ArrowUp, label: t.pages.moveUp, onSelect: () => editor.moveBlocksUp(ids[0]!) },
    blocks.length === 1 && { icon: ArrowDown, label: t.pages.moveDown, onSelect: () => editor.moveBlocksDown(ids[0]!) },
    { type: 'separator' },
    { icon: Trash, label: t.common.delete, danger: true, onSelect: () => { editor.removeBlocks(ids) } },
  ]
  return (
    <MenuContext.Provider value={open}>
      {children}
      <Menu items={items} open={!!at} onOpenChange={(o) => { if (!o) close() }} align="start" className="min-w-52">
        <span aria-hidden className="pointer-events-none fixed size-0" style={{ left: at?.x ?? 0, top: at?.y ?? 0 }} />
      </Menu>
    </MenuContext.Provider>
  )
}

/** Height of the middle of the first line of a block: handles stand next to the line, not next to the whole block. */
function middleOf(outer: HTMLElement): { left: number; y: number } | null {
  const content = outer.querySelector<HTMLElement>('.bn-block-content')
  if (!content) return null
  // A toggle has its arrow in front of the text, so the edge is the one of the whole block.
  const { left } = (content.closest('.bn-block') ?? content).getBoundingClientRect()
  const line = content.querySelector<HTMLElement>('[data-line]')?.getBoundingClientRect()
  if (line) return { left, y: line.top + Math.min(line.height, 44) / 2 }
  const text = content.querySelector<HTMLElement>('pre, .bn-inline-content, tr')
  const at = text ?? content
  const { lineHeight, paddingTop } = getComputedStyle(at)
  const height = at.tagName === 'TR' ? at.getBoundingClientRect().height : (Number.parseFloat(lineHeight) || 24)
  return { left, y: at.getBoundingClientRect().top + (Number.parseFloat(paddingTop) || 0) + height / 2 }
}

/** "+" and the grip beside the block under the pointer. */
export function Handles() {
  const t = useT()
  const editor = useBlockNoteEditor() as unknown as AnyEditor
  const side = useExtension(SideMenuExtension, { editor })
  const suggestions = useExtension(SuggestionMenu, { editor })
  const state = useExtensionState(SideMenuExtension, { editor })
  const menu = useBlockMenu()
  const box = useRef<HTMLDivElement>(null)
  const [place, setPlace] = useState<{ left: number; top: number } | null>(null)
  const id = state?.show ? state.blockId : undefined

  useLayoutEffect(() => {
    const outer = id && editor.domElement?.querySelector<HTMLElement>(`.bn-block-outer[data-id="${id}"]`)
    const frame = box.current?.offsetParent?.getBoundingClientRect()
    const at = outer && frame ? middleOf(outer) : null
    setPlace(at && frame ? { left: at.left - frame.left, top: at.y - frame.top } : null)
  }, [id, state, editor])
  useLayoutEffect(() => {
    side.setMenuElement(box.current ?? undefined)
    return () => side.setMenuElement(undefined)
  }, [side])

  const add = () => {
    const block = id && editor.getBlock(id)
    if (!block) return
    const empty = Array.isArray(block.content) && !block.content.length && block.type === 'paragraph'
    const target = empty ? block : editor.insertBlocks([{ type: 'paragraph' }], block, 'after')[0]!
    editor.setTextCursorPosition(target)
    editor.focus()
    suggestions.openSuggestionMenu('/')
  }
  const button = useMemo(() => 'grid h-6 place-items-center rounded-md text-ink-4 transition-colors hover:bg-hover hover:text-ink', [])
  return (
    <div
      ref={box} contentEditable={false} className={cx('absolute z-20 flex -translate-x-full -translate-y-1/2 pr-1 touch:hidden print:hidden', !place && 'invisible')}
      style={{ left: place?.left ?? 0, top: place?.top ?? 0 }}
    >
      <Tooltip label={t.pages.addBelow}><button type="button" tabIndex={-1} aria-label={t.pages.addBelow} onClick={add} className={cx(button, 'w-5')}><Plus size={14} weight="bold" /></button></Tooltip>
      <Tooltip label={t.pages.dragBlock}>
        <button
          type="button" tabIndex={-1} draggable aria-label={t.pages.dragBlock} className={cx(button, 'w-4.5 cursor-grab active:cursor-grabbing')}
          onDragStart={(e) => id && side.blockDragStart(e, id)} onDragEnd={side.blockDragEnd}
          onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); if (id) menu(blocksAt(editor, id), r.left, r.bottom) }}
        >
          <DotsSixVertical size={15} weight="bold" />
        </button>
      </Tooltip>
    </div>
  )
}
