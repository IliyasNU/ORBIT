import { CaretRight, CalendarDots, FileText, GraduationCap, type Icon, Kanban, MapTrifold, Sparkle, WarningCircle, X } from '@phosphor-icons/react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { AnimatePresence } from 'motion/react'
import * as motion from 'motion/react-m'
import { useEffect, useRef, useState } from 'react'
import { ApiError, data, http } from '@/api/client'
import { changeKind, discardImport, type Draft, type ImportItem, type ImportKind, improveImport, saveDraft } from '@/api/imports'
import { useCourses } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { row } from '@/lib/motion'
import { Button, errorText, IconButton, Menu, toast } from '@/ui'
import { Editor, isUnsure } from './Editors'

export const KIND_ICON: Record<ImportKind, Icon> = { syllabus: GraduationCap, timetable: CalendarDots, roadmap: MapTrifold, project: Kanban, notes: FileText }
const KINDS: ImportKind[] = ['syllabus', 'timetable', 'roadmap', 'project', 'notes']

function titleOf(item: ImportItem): string {
  const d = item.draft
  if (!d) return item.name
  if (d.kind === 'syllabus') return [d.course?.title, d.course?.code].filter(Boolean).join(' · ') || item.name
  if (d.kind === 'timetable') return item.name
  return d.title || item.name
}

/** What applying the draft would create, recomputed as the user edits. */
function useSummary() {
  const t = useT()
  const c = t.imports.count
  return (d: Draft | null | undefined): string[] => {
    if (!d) return []
    const on = <T extends { include?: boolean }>(rows?: T[]) => (rows ?? []).filter((x) => x.include !== false).length
    if (d.kind === 'syllabus') return [[on(d.items), c.items], [(d.components ?? []).length, c.components], [on(d.classes), c.classes], [(d.outline ?? []).length, c.outline]].filter(([x]) => (x as number) > 0).map(([x, f]) => (f as (n: number) => string)(x as number))
    if (d.kind === 'timetable') return [c.entries(on(d.entries))]
    if (d.kind === 'notes') return []
    return [c.stages((d.stages ?? []).length), c.steps((d.stages ?? []).reduce((s, x) => s + on(x.steps), 0))]
  }
}

const unsure = (d?: Draft | null) => (d?.kind === 'syllabus' ? (d.items ?? []).filter((x) => x.include && isUnsure(x)).length : 0)

/** Documents as one list. Each says what it contains; details open in place and save themselves. */
export function Review({ items, onChange, flush }: { items: ImportItem[]; onChange: (items: ImportItem[]) => void; flush: React.RefObject<() => Promise<unknown>> }) {
  const t = useT()
  const summary = useSummary()
  const courses = useCourses()
  const [open, setOpen] = useState<string | null>(null)
  const pending = useRef(new Map<string, { timer: ReturnType<typeof setTimeout>; draft: Draft }>())
  const latest = useRef(items)
  latest.current = items

  const push = (id: string) => {
    const entry = pending.current.get(id)
    if (!entry) return Promise.resolve()
    clearTimeout(entry.timer)
    pending.current.delete(id)
    return saveDraft(id, entry.draft).catch(toast.error)
  }
  // biome-ignore lint: the ref object is stable
  useEffect(() => {
    flush.current = () => Promise.all([...pending.current.keys()].map(push))
    return () => { void flush.current() }
  }, [])

  const edit = (id: string, draft: Draft) => {
    onChange(latest.current.map((x) => (x.id === id ? { ...x, draft } : x)))
    clearTimeout(pending.current.get(id)?.timer)
    pending.current.set(id, { draft, timer: setTimeout(() => void push(id), 600) })
  }
  const reread = async (id: string, kind: ImportKind) => {
    try { const fresh = await changeKind(id, kind); onChange(latest.current.map((x) => (x.id === id ? fresh : x))); setOpen(id) } catch (e) { toast.error(e) }
  }
  const improve = useMutation({
    mutationFn: async (id: string) => { await push(id); return improveImport(id) },
    onSuccess: (fresh) => { onChange(latest.current.map((x) => (x.id === fresh.id ? fresh : x))); toast.show(t.imports.improved) },
  })
  const { data: assistant } = useQuery({ queryKey: ['assistant-status'], queryFn: () => data(http.GET('/api/assistant/status')), staleTime: 60_000 })
  const remove = (item: ImportItem) => {
    onChange(latest.current.filter((x) => x.id !== item.id))
    if (item.status !== 'failed') void discardImport(item.id).catch(() => undefined)
  }

  return (
    <div className="border-t border-line">
      <AnimatePresence initial={false}>
        {items.map((item) => {
          const I = KIND_ICON[item.kind]
          const failed = item.status === 'failed' || !item.draft
          const into = item.draft && 'match_course_id' in item.draft ? courses.find((c) => c.id === (item.draft as { match_course_id?: string | null }).match_course_id) : undefined
          const facts = [...summary(item.draft), ...(into ? [titleOf(item).startsWith(into.title) ? t.imports.refresh : t.imports.into(into.title)] : [])]
          const doubts = unsure(item.draft)
          const expanded = open === item.id && !failed
          const warnings = item.draft?.warnings ?? []
          return (
            <motion.div key={item.id} {...row} className="overflow-clip border-b border-line">
              <div role="button" tabIndex={0} aria-expanded={expanded} onClick={() => !failed && setOpen(expanded ? null : item.id)} onKeyDown={(e) => { if (e.target === e.currentTarget && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); if (!failed) setOpen(expanded ? null : item.id) } }} className="flex min-h-15 items-center gap-3.5 py-2 outline-offset-[-2px]">
                <I size={20} className={cx('shrink-0', failed ? 'text-ink-4' : 'text-ink-2')} />
                <div className="min-w-0 flex-1">
                  <div className="flex min-w-0 items-center gap-2"><span className={cx('truncate font-medium', failed && 'text-ink-2')}>{titleOf(item)}</span></div>
                  <div className="text-sm text-ink-3 max-sm:line-clamp-2 sm:truncate">
                    {doubts > 0 && <span className="text-sun-ink sm:hidden">{t.imports.check(doubts)} · </span>}
                    {failed ? errorText(new ApiError(item.error ?? 'unreadable_file', 422)) : facts.length ? facts.join(' · ') : item.draft?.kind === 'notes' ? item.name : t.imports.nothing}
                  </div>
                </div>
                {doubts > 0 && <span className="flex shrink-0 items-center gap-1.5 text-sm text-sun-ink max-sm:hidden"><WarningCircle size={15} />{t.imports.check(doubts)}</span>}
                <span className="flex shrink-0 items-center" onClick={(e) => e.stopPropagation()}>
                  {!failed && <Menu items={[{ type: 'label', label: t.imports.readAs }, ...KINDS.map((k) => ({ type: 'check' as const, label: t.imports.kinds[k], icon: KIND_ICON[k], checked: k === item.kind, onSelect: () => k !== item.kind && void reread(item.id, k) }))]}><button type="button" className="rounded-md px-2 py-1 text-sm text-ink-2 hover:bg-hover">{t.imports.kinds[item.kind]}</button></Menu>}
                  <IconButton icon={X} size="sm" label={t.imports.remove} onClick={() => remove(item)} />
                </span>
                {!failed && <CaretRight size={13} weight="bold" className={cx('shrink-0 text-ink-4 transition-transform', expanded && 'rotate-90')} />}
              </div>
              {expanded && item.draft && (
                <div className="page-in pb-7 sm:pl-8.5">
                  {warnings.map((w) => t.imports.warnings[w.code] && <p key={w.code} className="mb-3 flex items-start gap-2 text-sm text-ink-2"><WarningCircle size={15} className="mt-0.5 shrink-0 text-sun-ink" />{t.imports.warnings[w.code]}</p>)}
                  <Editor key={item.method} draft={item.draft} onChange={(d) => edit(item.id, d)} />
                  {item.method === 'ai' ? <p className="mt-5 flex items-center gap-2 text-sm text-ink-3"><Sparkle size={14} />{t.imports.readByModel}</p> : assistant?.mode === 'ai' && item.kind !== 'notes' && (
                    <div className="mt-5 flex items-center gap-3"><Button size="sm" icon={Sparkle} busy={improve.isPending} onClick={() => improve.mutate(item.id)}>{t.imports.improve}</Button><span className="text-sm text-ink-3">{t.imports.improveHint}</span></div>
                  )}
                </div>
              )}
            </motion.div>
          )
        })}
      </AnimatePresence>
    </div>
  )
}
