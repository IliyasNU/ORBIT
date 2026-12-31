import type { Block, EventItem, Proposal, ProposedBlock } from '@/api/types'

/** One drawable thing on the calendar, whatever it is made of. */
export type Item = {
  key: string
  type: 'event' | 'block' | 'draft'
  title: string
  /** What a class is about beyond its course: "практика", "лабораторная". */
  detail?: string
  start: Date
  end: Date
  hue: string
  movable: boolean
  event?: EventItem
  block?: Block
  draft?: ProposedBlock
}

type Named = { title: string; name: string }
/** "Физика II · практика" says the course twice next to its colour: the course becomes the title, under its short name if it has one, and the rest a detail. */
export function splitTitle(title: string, course: Named | undefined): [string, string?] {
  if (!course || !title.startsWith(course.title)) return [title]
  const rest = title.slice(course.title.length)
  if (!rest) return [course.name]
  const detail = rest.match(/^\s*[·:,–—-]\s*(.+)$/)?.[1]
  return detail ? [course.name, detail] : [title]
}

/** Time planned for an exam or a quiz is for getting ready. Under the bare name it looks like the exam itself, on a wrong day. */
export const isPreparation = (x: { kind?: string | null }) => x.kind === 'exam' || x.kind === 'quiz'
export const plannedTitle = (x: { title: string; kind?: string | null }, prepare: (title: string) => string) => (isPreparation(x) ? prepare(x.title) : x.title)

type HueOf = (x: { course_id?: string | null; project_id?: string | null; color?: string | null }, fallback: string) => string

export function buildItems(events: EventItem[], blocks: Block[], proposal: Proposal | null | undefined, hueOf: HueOf, courseOf: (x: EventItem) => Named | undefined = () => undefined, prepare: (title: string) => string = (x) => x): Item[] {
  const out: Item[] = events.filter((e) => !e.all_day).map((event) => ({
    key: `e${event.id}${event.occurrence}`, type: 'event', title: splitTitle(event.title, courseOf(event))[0], detail: splitTitle(event.title, courseOf(event))[1], start: new Date(event.start_at), end: new Date(event.end_at), hue: hueOf(event, 'slate'), movable: !event.readonly && !event.task_id, event,
  }))
  const now = new Date()
  // While a proposal is open, it replaces the movable part of the plan inside its period.
  const replaced = (b: Block) => !!proposal && b.status === 'planned' && !b.pinned && new Date(b.start_at) > now && b.start_at.slice(0, 10) >= proposal.start_date
  for (const block of blocks) {
    if (block.status === 'missed' || replaced(block)) continue
    out.push({ key: `b${block.id}`, type: 'block', title: plannedTitle(block, prepare), start: new Date(block.start_at), end: new Date(block.end_at), hue: hueOf(block, block.color ?? 'slate'), movable: block.status === 'planned', block })
  }
  for (const draft of proposal?.blocks ?? []) {
    out.push({ key: `d${draft.key}`, type: 'draft', title: plannedTitle(draft, prepare), start: new Date(draft.start_at), end: new Date(draft.end_at), hue: hueOf(draft, draft.color ?? 'slate'), movable: true, draft })
  }
  return out
}

/** Judged by work with a date. Weekly norms of projects give way when a week is full. */
export const crowded = (w: { capacity: number; demand: number; norms?: number }) => w.capacity > 0 && w.demand - (w.norms ?? 0) > w.capacity * 1.05
