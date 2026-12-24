import { Archive, CaretRight, DotsThree, GraduationCap, PencilSimple, Plus, Trash, UploadSimple } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { useCreateCourse, useDeleteCourse } from '@/api/study'
import { data, http } from '@/api/client'
import type { Course, Term } from '@/api/types'
import { Page, PageTitle, Section } from '@/app/Page'
import { refresh } from '@/app/query'
import { useCourses, useTerms } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { toDate, useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import { Button, ContextMenu, Empty, IconButton, Menu, type MenuEntry, OrbitRing, toast } from '@/ui'
import { TermDialog, termWeek } from './TermDialog'

export default function Courses() {
  const t = useT()
  const f = useFormat()
  const nav = useNavigate()
  const today = useToday()
  const courses = useCourses()
  const terms = useTerms()
  const [params, setParams] = useSearchParams()
  const adding = params.has('new')
  const setAdding = (on: boolean) => setParams(on ? { new: '1' } : {}, { replace: true })
  const [term, setTerm] = useState<Term | 'new' | null>(null)
  const [showArchive, setShowArchive] = useState(false)

  const active = courses.filter((c) => !c.archived)
  const archived = courses.filter((c) => c.archived)
  const groups = [...terms.map((x) => ({ term: x as Term | null, rows: active.filter((c) => c.term_id === x.id) })), { term: null, rows: active.filter((c) => !terms.some((x) => x.id === c.term_id)) }]
    .filter((g) => g.rows.length || (g.term && toDate(g.term.end_date) >= today))

  return (
    <Page
      name={t.courses.title}
      actions={<><Button size="sm" variant="ghost" icon={UploadSimple} onClick={() => nav('/import')}><span className="max-sm:sr-only">{t.courses.importSyllabus}</span></Button><IconButton icon={Plus} label={t.courses.newCourse} onClick={() => setAdding(true)} /></>}
    >
      <PageTitle>{t.courses.title}</PageTitle>
      {adding && <NewCourse onClose={() => setAdding(false)} />}
      {!courses.length && !adding ? (
        <Empty icon={GraduationCap} title={t.courses.empty} text={t.courses.emptyText}>
          <Button variant="primary" icon={UploadSimple} onClick={() => nav('/import')}>{t.courses.importSyllabus}</Button><Button variant="ghost" onClick={() => setAdding(true)}>{t.courses.byHand}</Button>
        </Empty>
      ) : groups.map((g) => (
        <Section
          key={g.term?.id ?? 'none'} className="mt-6"
          title={g.term ? <>{g.term.name}<span className="ml-2 text-sm font-normal text-ink-3">{termWeek(g.term, today) ? t.courses.weekOf(...termWeek(g.term, today)!) : f.span(g.term.start_date, g.term.end_date)}</span></> : t.courses.noTerm}
          action={g.term && <IconButton icon={PencilSimple} size="sm" label={t.courses.editTerm} onClick={() => setTerm(g.term)} />}
        >
          {g.rows.map((c) => <CourseRow key={c.id} course={c} />)}
        </Section>
      ))}
      <div className="mt-6 flex items-center gap-4 text-sm text-ink-3">
        {courses.length > 0 && <button type="button" onClick={() => setTerm('new')} className="flex h-8 items-center gap-1.5 hover:text-ink"><Plus size={13} />{t.courses.newTerm}</button>}
        {archived.length > 0 && <button type="button" aria-expanded={showArchive} onClick={() => setShowArchive(!showArchive)} className="flex h-8 items-center gap-1.5 hover:text-ink"><CaretRight size={11} weight="bold" className={cx('transition-transform', showArchive && 'rotate-90')} />{t.courses.archived} · {archived.length}</button>}
      </div>
      {showArchive && archived.map((c) => <CourseRow key={c.id} course={c} />)}
      {term && <TermDialog term={term === 'new' ? null : term} onClose={() => setTerm(null)} />}
    </Page>
  )
}

export function useCourseMenu(course: Course, after?: () => void): MenuEntry[] {
  const t = useT()
  const remove = useDeleteCourse()
  const archive = (archived: boolean) => void data(http.PATCH('/api/courses/{course_id}', { params: { path: { course_id: course.id } }, body: { archived } as never })).then(() => refresh('courses', 'course', 'plan-status'), toast.error)
  return [
    { icon: Archive, label: course.archived ? t.courses.unarchive : t.courses.archive, onSelect: () => archive(!course.archived) },
    { type: 'separator' },
    { icon: Trash, danger: true, label: t.courses.delete, onSelect: () => { remove.mutate({ id: course.id, title: course.title }); after?.() } },
  ]
}

function CourseRow({ course: c }: { course: Course }) {
  const t = useT()
  const f = useFormat()
  const nav = useNavigate()
  const menu = useCourseMenu(c)
  return (
    <ContextMenu items={menu}>
      <div
        data-hue={c.color} data-row role="link" tabIndex={0} onClick={() => nav(`/courses/${c.id}`)} onKeyDown={(e) => e.key === 'Enter' && e.target === e.currentTarget && nav(`/courses/${c.id}`)}
        className="group/row -mx-2 flex min-h-14 items-center gap-3.5 rounded-lg px-2 py-2 hover:bg-hover"
      >
        <OrbitRing size={26} stroke={2.5} value={c.tasks_total ? c.tasks_done / c.tasks_total : 0} title={t.courses.progress(c.tasks_done ?? 0, c.tasks_total ?? 0)} />
        <div className="min-w-0 flex-1">
          <div className="truncate font-medium">{c.title}</div>
          <div className="truncate text-sm text-ink-3">{[c.code, c.instructor].filter(Boolean).join(' · ')}</div>
        </div>
        <div className="min-w-0 max-w-64 text-right max-sm:hidden">
          <div className="truncate text-ink-2">{c.next_due_title ?? <span className="text-ink-3">{t.courses.nothingDue}</span>}</div>
          {(c.next_due || c.passed) ? <div className="text-sm text-ink-3">{[c.next_due && f.relativeDay(c.next_due), c.passed && t.courses.passed(c.passed)].filter(Boolean).join(' · ')}</div> : null}
        </div>
        <div className="w-14 text-right text-section tabular-nums">{c.grade.current !== null ? f.percent(c.grade.current) : <span className="font-normal text-ink-4">—</span>}</div>
        <Menu items={menu}><IconButton icon={DotsThree} weight="bold" size="sm" label={t.common.more} onClick={(e) => e.stopPropagation()} className="opacity-0 focus-visible:opacity-100 aria-expanded:opacity-100 group-hover/row:opacity-100 max-md:hidden" /></Menu>
      </div>
    </ContextMenu>
  )
}

function NewCourse({ onClose }: { onClose: () => void }) {
  const t = useT()
  const nav = useNavigate()
  const create = useCreateCourse()
  const [title, setTitle] = useState('')
  useEffect(() => { document.querySelector<HTMLInputElement>('[data-new-course]')?.focus() }, [])
  const submit = () => title.trim() ? create.mutate({ title: title.trim() }, { onSuccess: (c) => nav(`/courses/${c.id}`) }) : onClose()
  return (
    <div className="-mx-2 mt-5 flex min-h-14 items-center gap-3.5 rounded-lg bg-hover px-2">
      <span className="size-6.5 rounded-full border-2 border-dashed border-line-strong" />
      <input data-new-course value={title} onChange={(e) => setTitle(e.target.value)} placeholder={t.courses.newHint} aria-label={t.courses.newHint} onBlur={() => !title.trim() && onClose()} onKeyDown={(e) => { if (e.key === 'Enter') submit(); if (e.key === 'Escape') onClose() }} className="min-w-0 flex-1 bg-transparent font-medium" />
      <Button size="sm" variant="primary" disabled={!title.trim()} busy={create.isPending} onMouseDown={(e) => e.preventDefault()} onClick={submit}>{t.common.create}</Button>
    </div>
  )
}
