import { useT } from '@/i18n'
import { Dialog, Kbd } from '@/ui'
import { ui, useUi } from './ui-state'

/** Every shortcut that works, grouped by where it works. */
export function Shortcuts() {
  const t = useT()
  const open = useUi((s) => s.shortcuts)
  const k = t.nav.keys
  const groups: [string, [string, string][]][] = [
    [k.everywhere, [['mod+k', t.nav.search], ['q', t.tasks.add], ['mod+j', t.nav.assistant], ['[', t.nav.collapse], ['?', t.nav.help]]],
    [k.go, [['g t', t.nav.today], ['g p', t.nav.plan], ['g a', t.nav.tasks], ['g s', t.nav.courses], ['g b', t.nav.projects], ['g r', t.nav.roadmaps], ['g g', t.nav.goals], ['g i', t.nav.insights]]],
    [k.plan, [['← →', k.shift], ['t', k.today], ['d w m s', k.views], ['n', k.event], ['b', k.build]]],
    [k.list, [['↑ ↓', k.walk], ['enter', k.open], ['space', k.done], ['x', k.select], ['f', k.find], ['del', k.remove]]],
  ]
  return (
    <Dialog open={open} onOpenChange={(o) => ui().set({ shortcuts: o })} title={t.nav.help} size="lg">
      <div className="gap-x-12 sm:columns-2">
        {groups.map(([title, rows]) => (
          <section key={title} className="mb-6 break-inside-avoid">
            <h3 className="mb-1 text-sm text-ink-3">{title}</h3>
            <dl>
              {rows.map(([keys, label]) => (
                <div key={keys} className="flex min-h-8 items-center justify-between gap-4">
                  <dt>{label}</dt>
                  <dd className="flex shrink-0 gap-1.5 text-ink-2">{keys.split(' ').map((x) => <Kbd key={x} keys={x} always />)}</dd>
                </div>
              ))}
            </dl>
          </section>
        ))}
      </div>
    </Dialog>
  )
}
