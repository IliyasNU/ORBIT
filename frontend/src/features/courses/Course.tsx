import { ArrowUpRight, CaretRight, Check, DotsThree, EnvelopeSimple, MapPin, Notebook, Paperclip, Plus, X } from '@phosphor-icons/react'
import { addDays } from 'date-fns'
import { useMemo, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { data, http } from '@/api/client'
import { useAddMaterial, useCourse, useDeleteMaterial, useUpdateCourse, useUpdateMaterial } from '@/api/study'
import type { Course as CourseT, CourseDetail, Material } from '@/api/types'
import { Page, Section } from '@/app/Page'
import { refresh } from '@/app/query'
import { useTerms } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isoDay, startOfWeek, toDate, useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import { Button, Empty, HueSwatches, IconButton, InlineEdit, ListSkeleton, Menu, Popover, Skeleton, toast } from '@/ui'
import { InlineCapture } from '../tasks/Capture'
import { TaskList } from '../tasks/TaskList'
import { materialIcon, QuietInput } from '../tasks/TaskPanel'
import { EventDialog } from '../plan/EventDialog'
import { splitTitle } from '../plan/model'
import { useCourseMenu } from './Courses'
import { Grade } from './Grade'
import { termWeek } from './TermDialog'

export default function Course() {
  const { id = '' } = useParams()
  const t = useT()
  const nav = useNavigate()
  const { data: detail, isError } = useCourse(id)
  if (isError) return <Page name={t.courses.title}><Empty title={t.errors.not_found}><Button onClick={() => nav('/courses')}>{t.courses.title}</Button></Empty></Page>
  if (!detail) return <Page name={t.courses.title} width="wide"><Skeleton className="h-7 w-80" /><Skeleton className="mt-3 h-4 w-48" /><div className="mt-10"><ListSkeleton rows={7} /></div></Page>
  return <Loaded key={id} detail={detail} />
}

function Loaded({ detail }: { detail: CourseDetail }) {
  const t = useT()
  const f = useFormat()
  const nav = useNavigate()
  const today = useToday()
  const c = detail.course
  const update = useUpdateCourse(c.id)
  const menu = useCourseMenu(c, () => nav('/courses'))
  const term = useTerms().find((x) => x.id === c.term_id)
  const week = term && termWeek(term, today)
  const [showDone, setShowDone] = useState(false)
  const tasks = detail.tasks.filter((x) => !x.parent_id)
  const open = tasks.filter((x) => x.status === 'todo' || x.status === 'doing')
  const passed = open.filter((x) => x.due_date && x.due_date < isoDay(today))
  const ahead = open.filter((x) => !passed.includes(x))
  const done = tasks.filter((x) => x.status === 'done').reverse()

  const openNotes = async () => {
    if (c.page_id) { nav(`/p/${c.page_id}`); return }
    try {
      const page = (await data(http.POST('/api/pages' as never, { body: { title: t.courses.notesTitle(c.title), icon: 'notebook', course_id: c.id } } as never))) as { id: string }
      await data(http.PATCH('/api/courses/{course_id}', { params: { path: { course_id: c.id } }, body: { page_id: page.id } as never }))
      await refresh('course', 'courses', 'pages')
      nav(`/p/${page.id}`)
    } catch (error) { toast.error(error) }
  }

  return (
    <Page
      name={c.title} width="wide"
      actions={<><Button size="sm" variant="ghost" icon={Notebook} aria-label={c.page_id ? t.courses.openNotes : t.courses.createNotes} onClick={() => void openNotes()}><span className="max-sm:hidden">{c.page_id ? t.courses.openNotes : t.courses.createNotes}</span></Button><Menu items={menu}><IconButton icon={DotsThree} weight="bold" label={t.common.more} /></Menu></>}
    >
      <div data-hue={c.color} className="mx-auto max-w-240">
        <div className="flex items-start gap-3">
          <Popover trigger={<button type="button" aria-label={t.common.color} className="tap mt-2 size-4 shrink-0 rounded-full bg-hue outline-offset-3 transition-transform hover:scale-110" />}><div className="w-40"><HueSwatches value={c.color} onChange={(color) => update.mutate({ color })} /></div></Popover>
          <div className="min-w-0 flex-1">
            <h1 className="contents"><InlineEdit value={c.title} onSave={(title) => update.mutate({ title })} label={t.courses.newHint} className="text-title!" /></h1>
            <p className="text-ink-2">{[c.code, term?.name, week && t.courses.weekOf(...week), c.credits && t.courses.creditsCount(c.credits)].filter(Boolean).join(' · ')}</p>
          </div>
        </div>
        {/* A task opened beside the page takes room away, so the width of the page decides about the second column. */}
        <div className="@container mt-6"><div className="grid gap-x-14 @[680px]:grid-cols-[minmax(0,1fr)_300px]">
          <div className="min-w-0">
            {passed.length > 0 && <Section title={t.tasks.groups.decide} className="mt-0! mb-6" count={passed.length}><TaskList tasks={passed} hideContext /></Section>}
            <Section title={t.courses.upcoming} className="mt-0!" count={ahead.length || undefined}>
              {!tasks.length && <p className="pb-1 text-ink-3">{t.courses.noWork}</p>}
              <TaskList tasks={ahead} hideContext />
              <InlineCapture defaults={{ course_id: c.id }} placeholder={t.courses.addWork} />
              {done.length > 0 && (
                <button type="button" aria-expanded={showDone} onClick={() => setShowDone(!showDone)} className="mt-2 flex h-8 items-center gap-1.5 text-sm text-ink-3 hover:text-ink"><CaretRight size={11} weight="bold" className={cx('transition-transform', showDone && 'rotate-90')} />{t.courses.finished} · {done.length}</button>
              )}
              {showDone && done.map((x) => <TaskList key={x.id} tasks={[x]} hideContext trailing={x.score !== null ? <span className="font-medium text-ink-2">{f.percent((100 * x.score!) / (x.max_score || 100))}</span> : undefined} />)}
            </Section>
            <Outline course={c} termStart={term?.start_date} onSave={(outline) => update.mutate({ outline })} />
          </div>
          <aside className="flex min-w-0 flex-col gap-8 @max-[680px]:mt-8">
            <Grade course={c} tasks={tasks} />
            <Classes detail={detail} />
            <Materials course={c} rows={detail.materials} />
            <About course={c} onSave={(p) => update.mutate(p)} />
          </aside>
        </div></div>
      </div>
    </Page>
  )
}

function Outline({ course: c, termStart, onSave }: { course: CourseT; termStart?: string; onSave: (o: CourseT['outline']) => void }) {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const [adding, setAdding] = useState(false)
  const [text, setText] = useState('')
  const rows = c.outline
  const monday = isoDay(startOfWeek(today))
  const dateOf = (r: CourseT['outline'][number]) => r.date ?? (r.week && termStart ? isoDay(addDays(startOfWeek(toDate(termStart)), (r.week - 1) * 7)) : null)
  const current = useMemo(() => rows.findLastIndex((r) => { const d = dateOf(r); return d !== null && isoDay(startOfWeek(toDate(d))) <= monday }), [rows, monday, termStart])
  const patch = (i: number, p: object) => onSave(rows.map((r, k) => (k === i ? { ...r, ...p } : r)))
  if (!rows.length && !adding) return <button type="button" onClick={() => setAdding(true)} className="mt-6 flex h-8 items-center gap-1.5 text-sm text-ink-3 hover:text-ink"><Plus size={13} />{t.courses.addTopic}</button>
  return (
    <Section title={t.courses.outline} action={<span className="flex items-center gap-2 text-sm text-ink-3 tabular-nums">{t.courses.outlineDone(rows.filter((r) => r.done).length, rows.length)}<IconButton icon={Plus} size="sm" label={t.courses.addTopic} onClick={() => setAdding(true)} /></span>}>
      <ol>
        {rows.map((r, i) => {
          const d = dateOf(r)
          const now = i === current && d !== null && isoDay(startOfWeek(toDate(d))) === monday
          return (
            // biome-ignore lint: topics are positional
            <li key={i} className="group/t -mx-2 flex min-h-9 items-center gap-3 rounded-lg px-2 hover:bg-hover touch:min-h-11">
              <button type="button" role="checkbox" aria-checked={r.done} aria-label={r.title} onClick={() => patch(i, { done: !r.done })} className={cx('relative grid size-4.5 shrink-0 place-items-center rounded-md border-[1.5px] transition-colors before:absolute before:-inset-2.5', r.done ? 'border-hue bg-hue text-canvas' : 'border-line-strong hover:border-ink-3')}>{r.done && <Check size={11} weight="bold" />}</button>
              <InlineEdit value={r.title} label={t.courses.outline} onSave={(title) => patch(i, { title })} className={cx('py-1.5', r.done && 'text-ink-3')} />
              <span className={cx('shrink-0 text-sm tabular-nums', now ? 'text-sun-ink' : 'text-ink-3')}>{r.week ? t.courses.week(r.week) : r.date ? f.dayShort(r.date) : ''}</span>
              <IconButton icon={X} size="sm" label={t.common.delete} onClick={() => onSave(rows.filter((_, k) => k !== i))} className="-mr-1 hidden group-hover/t:grid" />
            </li>
          )
        })}
      </ol>
      {adding && (
        <input
          autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder={t.courses.addTopic} aria-label={t.courses.addTopic} className="h-9 w-full bg-transparent pl-7.5"
          onBlur={() => { if (text.trim()) onSave([...rows, { title: text.trim(), week: null, date: null, done: false }]); setText(''); setAdding(false) }}
          onKeyDown={(e) => { if (e.key === 'Enter' && text.trim()) { onSave([...rows, { title: text.trim(), week: null, date: null, done: false }]); setText('') } if (e.key === 'Escape') { setText(''); setAdding(false) } }}
        />
      )}
    </Section>
  )
}

function Classes({ detail }: { detail: CourseDetail }) {
  const t = useT()
  const f = useFormat()
  const nav = useNavigate()
  const today = useToday()
  const [adding, setAdding] = useState(false)
  const c = detail.course
  return (
    <section>
      <div className="mb-1 flex min-h-8 items-center justify-between"><h2 className="text-section">{t.courses.classes}</h2><IconButton icon={Plus} size="sm" label={t.courses.addClass} onClick={() => setAdding(true)} /></div>
      {!detail.classes.length && <p className="text-ink-3">{t.courses.noClasses}</p>}
      {detail.classes.map((k) => (
        <button key={k.id} type="button" onClick={() => nav(k.next_at ? `/plan?date=${isoDay(new Date(k.next_at))}&event=${k.id}` : `/plan?date=${k.begins ?? isoDay(today)}`)} className="-mx-2 flex w-[calc(100%+16px)] items-start gap-3 rounded-lg px-2 py-1.5 text-left hover:bg-hover">
          <span className="w-16 shrink-0 font-medium">{k.weekdays.map((d) => f.weekdayShort(new Date(2024, 0, d))).join(', ')}</span>
          <span className="min-w-0 flex-1"><span className="tabular-nums">{k.start}–{k.end}</span>{k.begins && detail.classes.some((x) => !x.begins) && <span className="text-sm text-ink-3"> · {t.courses.classFrom(f.dayShort(k.begins))}</span>}<span className="flex min-w-0 items-center gap-1 text-sm text-ink-3">{k.title !== c.title && <span className="min-w-0 truncate">{splitTitle(k.title, { title: c.title, name: c.title })[1] ?? k.title}</span>}{k.location && <span className="flex shrink-0 items-center gap-1"><MapPin size={12} />{k.location}</span>}</span></span>
        </button>
      ))}
      {adding && <EventDialog course={c.id} title={c.title} onClose={() => setAdding(false)} />}
    </section>
  )
}

function Materials({ course: c, rows }: { course: CourseT; rows: Material[] }) {
  const t = useT()
  const add = useAddMaterial()
  const update = useUpdateMaterial()
  const remove = useDeleteMaterial()
  const [adding, setAdding] = useState(false)
  const [text, setText] = useState('')
  const file = useRef<HTMLInputElement>(null)
  const submit = () => {
    const v = text.trim()
    const link = /^(https?:\/\/|www\.)|^[\w-]+\.[a-z]{2,}\//i.test(v)
    if (v) add.mutate({ title: link ? v.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '') : v, url: link ? v : '', kind: link ? 'link' : 'book', course_id: c.id })
    setText('')
    setAdding(false)
  }
  const upload = async (files: FileList | null) => {
    for (const x of files ?? []) {
      const body = new FormData()
      body.append('file', x)
      try {
        const saved = (await data(http.POST('/api/files' as never, { body: body as never, bodySerializer: (b: unknown) => b } as never))) as { id: string; name: string }
        await add.mutateAsync({ title: saved.name, kind: 'file', file_id: saved.id, course_id: c.id })
      } catch (error) { toast.error(error) }
    }
  }
  return (
    <section>
      <div className="mb-1 flex min-h-8 items-center justify-between">
        <h2 className="text-section">{t.courses.materials}</h2>
        <span className="flex"><IconButton icon={Paperclip} size="sm" label={t.courses.upload} onClick={() => file.current?.click()} /><IconButton icon={Plus} size="sm" label={t.courses.addMaterial} onClick={() => setAdding(true)} /></span>
      </div>
      <input ref={file} type="file" multiple hidden onChange={(e) => { void upload(e.target.files); e.target.value = '' }} />
      {!rows.length && !adding && <p className="text-ink-3">{t.courses.noMaterials}</p>}
      {rows.map((m) => {
        const I = materialIcon[m.kind] ?? materialIcon.link!
        const href = m.file_id ? `/api/files/${m.file_id}/download` : m.url
        return (
          <div key={m.id} className="group/m -mx-2 flex min-h-8 items-center gap-2.5 rounded-lg px-2 py-1 hover:bg-hover touch:min-h-10">
            <I size={16} className="shrink-0 text-ink-3" />
            <span className={cx('min-w-0 flex-1', m.done && 'text-ink-3')}>
              {href ? <a href={href} target="_blank" rel="noreferrer noopener" className="line-clamp-2 hover:underline">{m.title}<ArrowUpRight size={12} className="ml-1 inline text-ink-4" /></a> : <span className="line-clamp-2">{m.title}</span>}
              {m.required && !m.done && <span className="text-sm text-ink-3">{t.courses.required}</span>}
            </span>
            <IconButton icon={Check} size="sm" active={m.done} label={t.common.done} onClick={() => update.mutate({ id: m.id, done: !m.done })} className="hidden group-hover/m:grid touch:grid" />
            <IconButton icon={X} size="sm" label={t.common.delete} onClick={() => remove.mutate(m.id)} className="hidden group-hover/m:grid touch:grid" />
          </div>
        )
      })}
      {adding && <input autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder={t.courses.materialHint} aria-label={t.courses.materialHint} className="h-9 w-full bg-transparent pl-6.5" onBlur={submit} onKeyDown={(e) => { if (e.key === 'Enter') submit(); if (e.key === 'Escape') { setText(''); setAdding(false) } }} />}
    </section>
  )
}

function About({ course: c, onSave }: { course: CourseT; onSave: (p: Partial<CourseT>) => void }) {
  const t = useT()
  const rows: [keyof CourseT & ('short_name' | 'code' | 'instructor' | 'email' | 'office_hours' | 'location'), string][] = [['short_name', t.courses.shortName], ['code', t.courses.code], ['instructor', t.courses.instructor], ['email', t.courses.email], ['office_hours', t.courses.office], ['location', t.courses.room]]
  return (
    <section>
      <h2 className="mb-1 flex min-h-8 items-center text-section">{t.courses.about}</h2>
      {rows.map(([k, label]) => (
        <div key={k} className="grid min-h-8 grid-cols-[104px_minmax(0,1fr)] items-center text-sm">
          <span className="text-ink-3">{label}</span>
          <span className="-ml-2.5 flex items-center"><QuietInput value={c[k]} label={label} placeholder={(k === 'short_name' && c.short_hint) || '—'} onSave={(v) => onSave({ [k]: v })} className="text-sm!" />{k === 'short_name' && !c.short_name && c.short_hint && <Button size="sm" variant="ghost" onClick={() => onSave({ short_name: c.short_hint })}>{t.courses.useShort}</Button>}{k === 'email' && c.email && <a href={`mailto:${c.email}`} aria-label={t.courses.email} className="tap text-ink-3 hover:text-ink"><EnvelopeSimple size={15} /></a>}</span>
        </div>
      ))}
    </section>
  )
}
