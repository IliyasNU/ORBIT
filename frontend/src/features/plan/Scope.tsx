import { useT } from '@/i18n'
import { Dialog } from '@/ui'

export type Scope = 'this' | 'following' | 'all'

export function ScopeDialog({ question, onPick, onClose }: { question: string; onPick: (s: Scope) => void; onClose: () => void }) {
  const t = useT()
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} size="sm" title={t.plan.event.scopeTitle} description={question}>
      <div className="-mx-2 flex flex-col">
        {(['this', 'following', 'all'] as Scope[]).map((s) => (
          <button key={s} type="button" onClick={() => onPick(s)} className="flex h-10 items-center rounded-lg px-3 text-left hover:bg-hover touch:h-12">{t.plan.event[s]}</button>
        ))}
      </div>
    </Dialog>
  )
}
