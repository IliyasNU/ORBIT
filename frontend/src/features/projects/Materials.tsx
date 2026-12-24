import { ArrowUpRight, Check, Paperclip, X } from '@phosphor-icons/react'
import { useRef, useState } from 'react'
import { data, http } from '@/api/client'
import { useAddMaterial, useDeleteMaterial, useMaterials, useUpdateMaterial } from '@/api/study'
import type { Material } from '@/api/types'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { IconButton, toast } from '@/ui'
import { materialIcon } from '../tasks/TaskPanel'

/** Links, books and files of a project: a short list that opens over the page and gets out of the way again. */
export function Materials({ projectId, autoFocus }: { projectId: string; autoFocus?: boolean }) {
  const t = useT()
  const { data: rows = [] } = useMaterials({ project_id: projectId })
  const add = useAddMaterial()
  const update = useUpdateMaterial()
  const remove = useDeleteMaterial()
  const [text, setText] = useState('')
  const file = useRef<HTMLInputElement>(null)

  const submit = () => {
    const v = text.trim()
    if (!v) return
    const url = /^(https?:\/\/|www\.)|^[\w-]+(\.[\w-]+)*\.[a-z]{2,}(\/|$)/i.test(v)
    add.mutate({ title: url ? v.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '') : v, url: url ? v : '', kind: url ? 'link' : 'book', project_id: projectId }, { onError: () => setText(v) })
    setText('')
  }
  const upload = async (files: FileList | null) => {
    for (const x of files ?? []) {
      const body = new FormData()
      body.append('file', x)
      try {
        const saved = (await data(http.POST('/api/files', { body: body as never, bodySerializer: (b: unknown) => b as never }))) as unknown as { id: string; name: string }
        await add.mutateAsync({ title: saved.name, kind: 'file', file_id: saved.id, project_id: projectId })
      } catch (error) { toast.error(error) }
    }
  }
  const drop = (m: Material) =>
    remove.mutate(m.id, {
      onSuccess: () => toast.undo(t.projects.materialRemoved(m.title), () => {
        const { title, url, kind, required, file_id, page_id } = m
        add.mutate({ title, url, kind, required, file_id, page_id, project_id: projectId }, { onSuccess: (again) => { if (m.done) update.mutate({ id: again.id, done: true }) } })
      }),
    })

  return (
    <div>
      {rows.length > 0 && (
        <ul className="scroll-area -mx-1.5 max-h-72">
          {rows.map((m) => {
            const I = materialIcon[m.kind] ?? materialIcon.link!
            const href = m.file_id ? `/api/files/${m.file_id}/download` : m.page_id ? `/p/${m.page_id}` : m.url
            return (
              <li key={m.id} className="group/m flex min-h-9 items-center gap-2.5 rounded-md px-1.5 py-1 hover:bg-hover touch:min-h-11">
                <I size={16} className="shrink-0 text-ink-3" />
                <span className={cx('min-w-0 flex-1', m.done && 'text-ink-3')}>
                  {href ? <a href={href} target="_blank" rel="noreferrer noopener" className="line-clamp-2 [overflow-wrap:anywhere] hover:underline">{m.title}<ArrowUpRight size={12} className="ml-1 inline text-ink-4" /></a> : <span className="line-clamp-2">{m.title}</span>}
                </span>
                <span className="flex opacity-0 focus-within:opacity-100 group-hover/m:opacity-100 touch:opacity-100">
                  <IconButton icon={Check} size="sm" active={m.done} label={t.common.done} onClick={() => update.mutate({ id: m.id, done: !m.done })} />
                  <IconButton icon={X} size="sm" label={t.common.delete} onClick={() => drop(m)} />
                </span>
              </li>
            )
          })}
        </ul>
      )}
      {!rows.length && <p className="pb-1 text-sm text-ink-3">{t.projects.noMaterials}</p>}
      <div className={cx('flex items-center gap-1', rows.length > 0 && 'mt-1 border-t border-line pt-1.5')}>
        <input
          autoFocus={autoFocus && !matchMedia('(hover: none)').matches} value={text} onChange={(e) => setText(e.target.value)} onBlur={submit} onKeyDown={(e) => { if (e.key === 'Enter') submit() }}
          placeholder={t.projects.addMaterial} aria-label={t.projects.addMaterial} className="h-8 min-w-0 flex-1 bg-transparent touch:h-10"
        />
        <IconButton icon={Paperclip} size="sm" label={t.projects.upload} onClick={() => file.current?.click()} />
      </div>
      <input ref={file} type="file" multiple hidden onChange={(e) => { void upload(e.target.files); e.target.value = '' }} />
    </div>
  )
}
