import { useT } from '@/i18n'
import { Dialog } from '@/ui'

export type Scope = 'this' | 'following' | 'all'

/** `series`: the change concerns the rhythm or the nature of the event, which one day cannot have of its own. */
export function ScopeDialog({ question, series, onPick, onClose }: { question: string; series?: boolean; onPick: (s: Scope) => void; onClose: () => void }) {
  const t = useT()
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} size="sm" title={t.plan.event.scopeTitle} description={question}>
      <div className="-mx-2 flex flex-col">
        {((series ? ['following', 'all'] : ['this', 'following', 'all']) as Scope[]).map((s) => (
          <button key={s} type="button" onClick={() => onPick(s)} className="flex h-10 items-center rounded-lg px-3 text-left hover:bg-hover touch:h-12">{t.plan.event[s]}</button>
        ))}
      </div>
    </Dialog>
  )
}
