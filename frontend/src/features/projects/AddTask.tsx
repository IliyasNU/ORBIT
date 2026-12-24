import { ArrowElbowDownLeft } from '@phosphor-icons/react'
import { useState } from 'react'
import { useAddTask } from '@/api/projects'
import type { Project, TaskCreate } from '@/api/types'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { Highlighted, useParsed } from '../tasks/Capture'

type Props = { project: Pick<Project, 'id' | 'kind'>; defaults?: Partial<TaskCreate>; placeholder?: string; autoFocus?: boolean; onClose?: () => void; onAdded?: () => void; className?: string }

/** Tasks written in plain words. The field stays ready for the next one until it is left. */
function useWriting({ project, defaults, onClose, onAdded }: Props) {
  const [text, setText] = useState('')
  const { parsed, fresh } = useParsed(text)
  const add = useAddTask(project)
  const submit = () => {
    const value = text.trim()
    if (!value) { onClose?.(); return }
    setText('')
    add.mutate({ text: value, parsed: fresh ? parsed : undefined, ...defaults }, { onError: () => setText(value) })
    onAdded?.()
  }
  const keys = (e: React.KeyboardEvent<HTMLElement>) => {
    if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); submit() }
    if (e.key === 'Escape') { e.stopPropagation(); setText(''); if (onClose) onClose(); else e.currentTarget.blur() }
  }
  return { text, setText, tokens: fresh ? (parsed?.tokens ?? []) : [], submit, keys }
}

export function AddRow(props: Props) {
  const t = useT()
  const [focused, setFocused] = useState(false)
  const w = useWriting(props)
  const label = props.placeholder ?? t.projects.addTask[props.project.kind]
  return (
    <div data-nodrag className={cx('flex min-h-9 items-center gap-3 rounded-lg touch:min-h-11', props.className)}>
      <span className={cx('size-4.5 shrink-0 rounded-full border-[1.5px] border-dashed transition-colors', focused ? 'border-ink-3' : 'border-ink-4')} />
      <div className="relative min-w-0 flex-1">
        <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden whitespace-pre text-base leading-9 text-transparent max-md:text-[16px]"><Highlighted text={w.text} tokens={w.tokens} /></div>
        <input
          autoFocus={props.autoFocus} value={w.text} placeholder={label} aria-label={label} onChange={(e) => w.setText(e.target.value)} onKeyDown={w.keys}
          onFocus={() => setFocused(true)} onBlur={() => { setFocused(false); if (!w.text.trim()) props.onClose?.() }} className="relative h-9 w-full bg-transparent"
        />
      </div>
      {w.text && <ArrowElbowDownLeft size={14} className="text-ink-4" />}
    </div>
  )
}

/** The same field as a card on the board. */
export function AddCard(props: Props) {
  const t = useT()
  const w = useWriting(props)
  const label = props.placeholder ?? t.projects.addTask[props.project.kind]
  return (
    <div data-nodrag className="relative rounded-lg bg-raised px-3 py-2.5 shadow-lift">
      <div className="relative">
        <div aria-hidden className="pointer-events-none absolute inset-0 whitespace-pre-wrap break-words text-transparent max-md:text-[16px]"><Highlighted text={w.text} tokens={w.tokens} /></div>
        <textarea
          autoFocus rows={2} value={w.text} placeholder={label} aria-label={label} onChange={(e) => w.setText(e.target.value.replace(/\n/g, ' '))} onKeyDown={w.keys}
          onBlur={() => { if (w.text.trim()) w.submit(); props.onClose?.() }} className="relative block field-sizing-content min-h-10 w-full resize-none bg-transparent"
        />
      </div>
    </div>
  )
}
