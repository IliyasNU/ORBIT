import { useT } from '@/i18n'
import { Dialog, Kbd } from '@/ui'
import { ui, useUi } from './ui-state'

export function Shortcuts() {
  const t = useT()
  const open = useUi((s) => s.shortcuts)
  const rows: [string, string][] = [
    ['mod+k', t.nav.search], ['q', t.tasks.add], ['mod+j', t.nav.assistant], ['[', t.nav.collapse], ['g t', t.nav.today], ['g p', t.nav.plan], ['g a', t.nav.tasks], ['g s', t.nav.courses],
    ['g b', t.nav.projects], ['g r', t.nav.roadmaps], ['g g', t.nav.goals], ['g i', t.nav.insights], ['?', t.nav.help],
  ]
  return (
    <Dialog open={open} onOpenChange={(o) => ui().set({ shortcuts: o })} title={t.nav.help} size="sm">
      <dl className="grid grid-cols-[1fr_auto] gap-y-2.5">
        {rows.map(([keys, label]) => (
          <div key={keys} className="contents">
            <dt>{label}</dt>
            <dd className="flex gap-1.5 text-ink-2">{keys.split(' ').map((k) => <Kbd key={k} keys={k} />)}</dd>
          </div>
        ))}
      </dl>
    </Dialog>
  )
}
