import { ClipboardText, FileArrowUp } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { Button, TextArea } from '@/ui'

const ACCEPT = '.pdf,.docx,.xlsx,.csv,.tsv,.ics,.md,.markdown,.txt,.opml,.json'

/** Files can be dropped anywhere on the page, chosen, or pasted as text. */
export function Dropzone({ onFiles, onText, busy, small }: { onFiles: (f: File[]) => void; onText: (t: string) => void; busy?: boolean; small?: boolean }) {
  const t = useT()
  const [over, setOver] = useState(false)
  const [pasting, setPasting] = useState(false)
  const [text, setText] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const drop = useRef(onFiles)
  drop.current = onFiles

  useEffect(() => {
    let depth = 0
    const has = (e: DragEvent) => e.dataTransfer?.types.includes('Files')
    const enter = (e: DragEvent) => { if (has(e)) { depth++; setOver(true) } }
    const leave = (e: DragEvent) => { if (has(e) && --depth <= 0) { depth = 0; setOver(false) } }
    const allow = (e: DragEvent) => { if (has(e)) e.preventDefault() }
    const done = (e: DragEvent) => {
      if (!has(e)) return
      e.preventDefault()
      depth = 0
      setOver(false)
      const files = [...(e.dataTransfer?.files ?? [])]
      if (files.length) drop.current(files)
    }
    const paste = (e: ClipboardEvent) => {
      const files = [...(e.clipboardData?.files ?? [])]
      if (files.length) { e.preventDefault(); drop.current(files) }
    }
    window.addEventListener('dragenter', enter)
    window.addEventListener('dragleave', leave)
    window.addEventListener('dragover', allow)
    window.addEventListener('drop', done)
    window.addEventListener('paste', paste)
    return () => {
      window.removeEventListener('dragenter', enter)
      window.removeEventListener('dragleave', leave)
      window.removeEventListener('dragover', allow)
      window.removeEventListener('drop', done)
      window.removeEventListener('paste', paste)
    }
  }, [])

  if (pasting) {
    return (
      <div>
        <TextArea autoFocus rows={8} maxRows={18} value={text} onChange={(e) => setText(e.target.value)} placeholder={t.imports.pasteHint} aria-label={t.imports.pasteHint} className="w-full" />
        <div className="mt-2 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => { setPasting(false); setText('') }}>{t.common.cancel}</Button>
          <Button variant="primary" disabled={text.trim().length < 10} busy={busy} onClick={() => { onText(text); setPasting(false); setText('') }}>{t.imports.parse}</Button>
        </div>
      </div>
    )
  }
  return (
    <div className={cx('flex items-center rounded-xl border-[1.5px] border-dashed transition-colors', over ? 'border-sun bg-sun-soft' : 'border-line-strong', small ? 'flex-wrap gap-x-3 gap-y-2 px-4 py-2.5' : 'flex-col px-6 py-12 text-center max-sm:py-9')}>
      <input ref={input} type="file" multiple hidden accept={ACCEPT} onChange={(e) => { const files = [...(e.target.files ?? [])]; if (files.length) onFiles(files); e.target.value = '' }} />
      <FileArrowUp size={small ? 18 : 28} className={over ? 'text-sun-ink' : 'text-ink-3'} />
      <div className={cx(small ? 'flex-1 whitespace-nowrap' : 'mt-3')}>
        <div className={cx(!small && 'font-medium')}>{over ? t.imports.dropActive : small ? t.imports.addMore : <><span className="touch:hidden">{t.imports.drop}</span><span className="hidden touch:inline">{t.imports.dropTouch}</span></>}</div>
        {!small && <div className="mt-0.5 text-sm text-ink-3">{t.imports.formats}</div>}
      </div>
      <div className={cx('flex flex-wrap justify-center gap-2', !small && 'mt-5')}>
        <Button size={small ? 'sm' : 'md'} variant={small ? 'secondary' : 'primary'} busy={busy} onClick={() => input.current?.click()}>{t.imports.choose}</Button>
        <Button size={small ? 'sm' : 'md'} variant="ghost" icon={ClipboardText} onClick={() => setPasting(true)}>{t.imports.paste}</Button>
      </div>
    </div>
  )
}
