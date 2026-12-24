import { useRef, useState } from 'react'
import { type ImportItem, parseDocuments, useApplyImports, useUndoImport } from '@/api/imports'
import { t } from '@/i18n'
import { toast } from '@/ui'

/** Shared by the import screen and onboarding: reading, reviewing, applying and undoing as one flow. */
export function useImportFlow() {
  const [items, setItems] = useState<ImportItem[]>([])
  const [reading, setReading] = useState(0)
  const [applied, setApplied] = useState<ImportItem[]>([])
  const flush = useRef<() => Promise<unknown>>(async () => undefined)
  const apply = useApplyImports()
  const undo = useUndoImport()

  const read = async (files: File[], text = '') => {
    const amount = files.length || 1
    setReading((x) => x + amount)
    try {
      const fresh = await parseDocuments(files, text)
      setItems((old) => [...old, ...fresh])
    } catch (error) {
      toast.error(error)
    } finally {
      setReading((x) => x - amount)
    }
  }
  const ready = items.filter((x) => x.status === 'draft' && x.draft)
  const confirm = async () => {
    await flush.current()
    const done = await apply.mutateAsync(ready.map((x) => x.id))
    setApplied(done)
    setItems((old) => old.filter((x) => !done.some((d) => d.id === x.id)))
    const fresh = done.some((x) => Object.keys(x.result?.created ?? {}).length)
    toast.undo(fresh ? t().imports.doneText : t().imports.known, () => void revert(done))
    return done
  }
  const revert = async (rows: ImportItem[]) => {
    try {
      // Later documents may build on courses created by earlier ones, so they are taken back first.
      let kept = 0
      for (const x of [...rows].reverse()) kept += (await undo.mutateAsync(x.id)).result?.kept?.tasks ?? 0
      setApplied([])
      toast.show(t().imports.undone, kept ? t().imports.undoneKept(kept) : undefined)
    } catch { /* the mutation has already shown what went wrong */ }
  }
  return { items, setItems, read, reading, ready, confirm, applying: apply.isPending, applied, setApplied, revert, flush }
}

/** "5 курсов · 72 задачи · 18 занятий" */
export function createdText(rows: ImportItem[]): string {
  const c = t().imports.created
  const sum: Record<string, number> = {}
  for (const r of rows) for (const [k, v] of Object.entries(r.result?.created ?? {})) sum[k] = (sum[k] ?? 0) + v
  const updated = rows.reduce((x, r) => x + (r.result?.updated ?? 0), 0)
  const made = (Object.keys(c) as (keyof typeof c)[]).filter((k) => sum[k]).map((k) => c[k](sum[k]!))
  // The same document again, or a newer version of it: what is known already is not doubled, only dates may have moved.
  return made.length || !rows.length ? made.join(' · ') : [t().imports.known, updated > 0 && t().imports.updated(updated)].filter(Boolean).join(' · ')
}
