import { CaretCircleRight, CheckSquare, Code, type Icon, Info, ListBullets, ListNumbers, Quotes, TextHOne, TextHThree, TextHTwo, TextT } from '@phosphor-icons/react'
import { textOf } from './doc'
import type { AnyEditor } from './scope'

/** Kinds of text a line can be turned into, with the characters that do the same while typing. */
export const KINDS = [
  { key: 'paragraph', type: 'paragraph', icon: TextT, typed: '' },
  { key: 'h1', type: 'heading', props: { level: 1 }, icon: TextHOne, typed: '#' },
  { key: 'h2', type: 'heading', props: { level: 2 }, icon: TextHTwo, typed: '##' },
  { key: 'h3', type: 'heading', props: { level: 3 }, icon: TextHThree, typed: '###' },
  { key: 'check', type: 'checkListItem', icon: CheckSquare, typed: '[]' },
  { key: 'bullet', type: 'bulletListItem', icon: ListBullets, typed: '-' },
  { key: 'number', type: 'numberedListItem', icon: ListNumbers, typed: '1.' },
  { key: 'toggle', type: 'toggleListItem', icon: CaretCircleRight, typed: '' },
  { key: 'quote', type: 'quote', icon: Quotes, typed: '>' },
  { key: 'callout', type: 'callout', icon: Info, typed: '' },
  { key: 'code', type: 'codeBlock', icon: Code, typed: '```' },
] as const satisfies readonly { key: string; type: string; props?: { level: number }; icon: Icon; typed: string }[]
export type TextKind = (typeof KINDS)[number]

export const kindOfBlock = (type: string, level?: unknown): TextKind | undefined =>
  KINDS.find((k) => k.type === type && (!('props' in k) || k.props.level === level))

export function turnInto(editor: AnyEditor, ids: string[], kind: TextKind) {
  editor.transact(() => {
    for (const id of ids) {
      const block = editor.getBlock(id)
      if (!block || !kindOfBlock(block.type, block.props.level)) continue
      // Code holds plain text only, so formatting is dropped on the way in and out.
      const plain = (block.type === 'codeBlock') !== (kind.type === 'codeBlock')
      editor.updateBlock(block, { type: kind.type, ...('props' in kind && { props: kind.props }), ...(plain && { content: textOf(block.content) }) })
    }
  })
}

/** The editor's own colour names next to the hues of the interface. */
export const COLORS = [['gray', 'slate'], ['blue', 'blue'], ['green', 'green'], ['yellow', 'amber'], ['orange', 'orange'], ['red', 'red'], ['pink', 'pink'], ['purple', 'violet']] as const
