import { ArrowLeft, X } from '@phosphor-icons/react'
import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { type Doc, type PageOut, restoreVersion, useVersion, useVersions, type Version } from '@/api/pages'
import { SidePanel } from '@/app/SidePanel'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isoDay, useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import { Button, Empty, IconButton, Skeleton, toast } from '@/ui'
import { putDoc } from './bus'
import type { Saver } from './saver'

const Reader = lazy(() => import('./editor/Editor').then((m) => ({ default: m.Reader })))

/** Earlier versions of a page: a list by days, one of them to read, and a way back to it. */
export default function History({ page, saver, onClose }: { page: PageOut; saver: Saver; onClose: () => void }) {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const { data: versions, isPending } = useVersions(page.id)
  const [picked, setPicked] = useState<Version | null>(null)
  const [busy, setBusy] = useState(false)
  const head = useRef<HTMLHeadingElement>(null)
  // The menu this was opened from gives its focus back first; then the panel takes it.
  useEffect(() => {
    const timer = setTimeout(() => head.current?.focus({ preventScroll: true }), 160)
    return () => clearTimeout(timer)
  }, [])
  const { data: version } = useVersion(page.id, picked?.id ?? null)
  const days = useMemo(() => {
    const out = new Map<string, Version[]>()
    for (const v of versions ?? []) { const day = isoDay(new Date(v.created_at)); out.set(day, [...(out.get(day) ?? []), v]) }
    return [...out]
  }, [versions])
  const when = (v: Version) => `${f.relativeDay(new Date(v.created_at), today)}, ${f.time(new Date(v.created_at))}`

  const restore = async () => {
    if (!picked) return
    setBusy(true)
    try {
      await saver.flush()
      const mine = saver.content
      const next = await restoreVersion(page.id, picked.id)
      saver.reset(next)
      putDoc(page.id, next.content)
      const label = t.pages.restored(when(picked))
      if (page.kind === 'database') toast.show(label)
      else toast.undo(label, () => { putDoc(page.id, mine); saver.write(mine) })
      setPicked(null)
    } catch (error) { toast.error(error) } finally { setBusy(false) }
  }

  return (
    <SidePanel title={t.pages.history} onClose={picked ? () => setPicked(null) : onClose}>
      <header className="flex h-13 shrink-0 items-center gap-1.5 px-4">
        {picked && <IconButton icon={ArrowLeft} label={t.common.back} onClick={() => setPicked(null)} className="-ml-2" />}
        <h2 ref={head} tabIndex={-1} className="min-w-0 flex-1 truncate text-section outline-none">{picked ? when(picked) : t.pages.history}</h2>
        <IconButton icon={X} label={t.common.close} onClick={onClose} className="-mr-2" />
      </header>
      {picked ? (
        <>
          <div key={picked.id} className="scroll-area page-in min-h-0 flex-1 px-4 pb-6">
            {version ? (
              <>
                {picked.title && <div className="mb-2 mt-1 text-title">{picked.title}</div>}
                {version.content.length ? <Suspense fallback={<Lines />}><Reader doc={version.content as Doc} /></Suspense>
                  : <p className="whitespace-pre-line text-ink-3">{picked.kind === 'structure' ? picked.preview : t.pages.emptyVersion}</p>}
              </>
            ) : <Lines />}
          </div>
          <div className="shrink-0 border-t border-line px-4 py-3 max-md:pb-safe"><Button variant="primary" busy={busy} onClick={() => void restore()} className="w-full">{t.pages.restoreVersion}</Button></div>
        </>
      ) : (
        <div className="scroll-area min-h-0 flex-1 px-2 pb-6">
          {isPending ? <div className="px-2"><Lines /></div> : !days.length ? <Empty title={t.pages.noVersions} text={t.pages.noVersionsText} /> : days.map(([day, list]) => (
            <section key={day} className="mb-3">
              <h3 className="px-2 pb-1 pt-1.5 text-xs text-ink-3">{f.relativeDay(day, today)}</h3>
              {list.map((v) => (
                <button key={v.id} type="button" onClick={() => setPicked(v)} className="flex w-full items-baseline gap-3 rounded-lg px-2 py-2 text-left transition-colors hover:bg-hover">
                  <span className="w-10 shrink-0 tabular-nums">{f.time(new Date(v.created_at))}</span>
                  <span className={cx('line-clamp-2 min-w-0 flex-1 text-sm', v.preview ? 'text-ink-2' : 'text-ink-4')}>{v.kind === 'structure' ? `${t.pages.structure}: ${v.preview}` : v.preview || t.pages.emptyVersion}</span>
                  {v.kind === 'content' && <span className="shrink-0 text-xs text-ink-3 tabular-nums">{t.pages.words(v.words)}</span>}
                </button>
              ))}
            </section>
          ))}
        </div>
      )}
    </SidePanel>
  )
}

const Lines = () => <div aria-busy="true" className="space-y-3 pt-2">{['w-11/12', 'w-3/4', 'w-5/6', 'w-1/2'].map((w) => <Skeleton key={w} className={cx('h-3.5', w)} />)}</div>
