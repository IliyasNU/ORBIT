import { Bell, CalendarBlank, CalendarCheck, Clock, FlagBanner, GearSix, type Icon, SunHorizon, Timer } from '@phosphor-icons/react'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { data, http, type Schemas } from '@/api/client'
import { undoProposal } from '@/api/planner'
import { queryClient } from '@/app/query'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { Button, Empty, IconButton, Popover, toast } from '@/ui'

type Item = Schemas['NotificationOut']
type List = Schemas['NotificationsOut']
const ICON: Record<Item['kind'], Icon> = { digest: SunHorizon, event: CalendarBlank, block: Timer, deadline: FlagBanner, reminder: Clock, review: CalendarCheck, plan: CalendarBlank }

export const useNotifications = () => useQuery({ queryKey: ['notifications'], queryFn: () => data(http.GET('/api/notifications')), refetchInterval: 60_000 })

/** A quiet list. The only signal is a small sun; there is no number to work down. */
export function NotificationBell() {
  const t = useT()
  const f = useFormat()
  const nav = useNavigate()
  const [open, setOpen] = useState(false)
  const { data: list } = useNotifications()
  const items = list?.items ?? []

  const markRead = (ids?: string[]) => {
    const now = new Date().toISOString()
    queryClient.setQueryData<List>(['notifications'], (old) => old && { unread: ids ? Math.max(0, old.unread - ids.length) : 0, items: old.items.map((x) => (!ids || ids.includes(x.id) ? { ...x, read_at: x.read_at ?? now } : x)) })
    void data(http.POST('/api/notifications/read', { body: ids ? { ids, all: false } : { ids: [], all: true } })).catch(toast.error)
  }
  const pick = (x: Item) => { if (!x.read_at) markRead([x.id]); setOpen(false); if (x.link) nav(x.link) }

  return (
    <Popover
      open={open} onOpenChange={setOpen} className="w-92 max-w-[calc(100vw-20px)] overflow-hidden p-0"
      trigger={
        <button type="button" aria-label={list?.unread ? t.notifications.unread : t.notifications.title} className="relative grid size-8 place-items-center rounded-md text-ink-3 transition-colors hover:bg-hover hover:text-ink aria-expanded:bg-active aria-expanded:text-ink touch:size-10">
          <Bell size={17} />
          {!!list?.unread && <span className="absolute right-1.75 top-1.75 size-1.75 rounded-full bg-sun ring-2 ring-sunken" />}
        </button>
      }
    >
      <div className="flex h-11 items-center justify-between pl-4 pr-2">
        <h2 className="text-section">{t.notifications.title}</h2>
        <span className="flex items-center">
          {!!list?.unread && <Button size="sm" variant="ghost" onClick={() => markRead()}>{t.notifications.readAll}</Button>}
          <IconButton icon={GearSix} size="sm" label={t.notifications.settings} onClick={() => { setOpen(false); nav('/settings/notifications') }} />
        </span>
      </div>
      {items.length ? (
        <ul className="scroll-area max-h-[60vh] px-1.5 pb-1.5">
          {items.map((x) => {
            const I = ICON[x.kind]
            const proposal = x.kind === 'plan' ? (x.meta.proposal_id as string | undefined) : undefined
            return (
              <li key={x.id} className="rounded-lg hover:bg-hover">
                <button type="button" onClick={() => pick(x)} className="flex w-full items-start gap-3 px-2.5 py-2 text-left">
                  <I size={17} className={cx('mt-0.5 shrink-0', x.read_at ? 'text-ink-4' : 'text-sun-ink')} />
                  <span className="min-w-0 flex-1"><span className={cx('block', !x.read_at && 'font-medium')}>{x.title}</span>{x.body && <span className="mt-0.5 line-clamp-3 whitespace-pre-line text-sm text-ink-2">{x.body}</span>}</span>
                  <span className="shrink-0 text-sm text-ink-3">{f.relativeDay(x.deliver_at) === t.dates.today ? f.time(x.deliver_at) : f.dayShort(x.deliver_at)}</span>
                </button>
                {proposal && !x.read_at && <Button size="sm" variant="ghost" className="mb-1.5 ml-9" onClick={() => { markRead([x.id]); void undoProposal(proposal) }}>{t.notifications.undoPlan}</Button>}
              </li>
            )
          })}
        </ul>
      ) : <Empty title={t.notifications.empty} text={t.notifications.emptyText} className="py-10!" />}
    </Popover>
  )
}
