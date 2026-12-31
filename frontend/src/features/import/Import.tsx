import { CalendarPlus, CheckCircle, CircleNotch } from '@phosphor-icons/react'
import { useNavigate } from 'react-router'
import { useImports } from '@/api/imports'
import { usePropose } from '@/api/planner'
import { Page, PageTitle, Section } from '@/app/Page'
import { useT } from '@/i18n'
import { useFormat } from '@/lib/format'
import { Button } from '@/ui'
import { Dropzone } from './Dropzone'
import { KIND_ICON, Review } from './Review'
import { createdText, useImportFlow } from './useImport'

export default function Import() {
  const t = useT()
  const f = useFormat()
  const i = t.imports
  const nav = useNavigate()
  const flow = useImportFlow()
  const propose = usePropose()
  const { data: recent = [] } = useImports()
  const history = recent.filter((x) => x.status === 'applied' || x.status === 'undone').slice(0, 12)
  const busy = flow.reading > 0

  return (
    <Page name={i.title} width="wide">
      <div className="mx-auto max-w-220">
        <PageTitle>{i.title}</PageTitle>
        <p className="mt-1 max-w-150 text-ink-2">{i.lead}</p>
        {flow.applied.length > 0 && (
          <div className="page-in mt-6 flex items-center gap-4 border-y border-line py-4 max-sm:flex-wrap">
            <CheckCircle size={24} weight="fill" className="shrink-0 text-sun" />
            <div className="min-w-0 flex-1"><div className="font-medium">{i.done}</div><div className="text-ink-2">{createdText(flow.applied)}</div></div>
            <Button variant="ghost" onClick={() => nav('/courses')}>{i.openCourses}</Button>
            <Button variant="primary" icon={CalendarPlus} busy={propose.isPending} onClick={() => propose.mutate({}, { onSuccess: () => nav('/plan') })}>{i.buildPlan}</Button>
          </div>
        )}
        <div className="mt-6"><Dropzone small={flow.items.length > 0} busy={busy} onFiles={(files) => void flow.read(files)} onText={(text) => void flow.read([], text)} /></div>
        {busy && <p className="mt-4 flex items-center gap-2 text-ink-2" aria-live="polite"><CircleNotch size={15} className="animate-spin" />{i.reading(flow.reading)}</p>}
        {flow.items.length > 0 && (
          <Section
            title={i.review} count={flow.items.length} className="mt-7"
            action={flow.ready.length > 0 && <Button variant="primary" busy={flow.applying} disabled={busy} onClick={() => void flow.confirm()}>{flow.ready.length !== flow.items.length ? i.addSelected(flow.ready.length) : flow.items.length === 1 ? i.add : i.addAll}</Button>}
          >
            <p className="-mt-1 mb-3 text-ink-2">{i.reviewText}</p>
            <Review items={flow.items} onChange={flow.setItems} flush={flow.flush} />
          </Section>
        )}
        {history.length > 0 && !flow.items.length && (
          <Section title={i.recent}>
            {history.map((x) => {
              const I = KIND_ICON[x.kind]
              return (
                <div key={x.id} className="flex min-h-10 items-center gap-3">
                  <I size={17} className="shrink-0 text-ink-3" />
                  <span className="min-w-0 flex-1 max-lg:py-1.5 lg:flex lg:items-center lg:gap-3">
                    <span className="block truncate lg:min-w-0 lg:flex-1">{x.name}</span>
                    <span className="block text-sm text-ink-3">{x.status === 'applied' ? createdText([x]) || i.applied : i.undoneState} · {f.relativeDay(x.created_at)}</span>
                  </span>
                  {x.status === 'applied' && <Button size="sm" variant="ghost" onClick={() => void flow.revert([x])}>{t.common.undo}</Button>}
                </div>
              )
            })}
          </Section>
        )}
      </div>
    </Page>
  )
}
