import type { SuggestionMenuProps } from '@blocknote/react'
import { type ReactNode, useEffect, useMemo, useRef } from 'react'
import { usePageTree, placeName } from '@/api/pages'
import { useCourses, useProjects } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { match } from '@/ui'
import { PageGlyph } from '../actions'

export type Suggestion = { key: string; title: string; group: string; icon: ReactNode; hint?: string; run: () => void }

/** The menu under the cursor for "/", "@" and "[[". */
export function Suggest({ items, selectedIndex, onItemClick, loadingState }: SuggestionMenuProps<Suggestion>) {
  const t = useT()
  const list = useRef<HTMLDivElement>(null)
  // Scrolls only the menu itself, never the page behind it.
  // biome-ignore lint: the chosen line is found in the DOM after each change
  useEffect(() => {
    const box = list.current
    const item = box?.querySelector<HTMLElement>('[aria-selected=true]')
    if (!box || !item) return
    if (selectedIndex === 0) box.scrollTop = 0
    else if (item.offsetTop < box.scrollTop + 4) box.scrollTop = item.offsetTop - 28
    else if (item.offsetTop + item.offsetHeight > box.scrollTop + box.clientHeight - 4) box.scrollTop = item.offsetTop + item.offsetHeight - box.clientHeight + 4
  }, [selectedIndex, items])
  if (loadingState === 'loading-initial') return null
  return (
    <div ref={list} id="bn-suggestion-menu" role="listbox" aria-label={t.pages.insert} className="scroll-area relative max-h-[inherit] w-72 animate-in rounded-xl bg-raised p-1 text-base shadow-pop">
      {!items.length && <div className="px-2 py-2 text-ink-3">{t.pages.nothingFound}</div>}
      {items.map((item, i) => (
        <div key={item.key}>
          {item.group !== items[i - 1]?.group && <div className={cx('px-2 pb-1 text-xs text-ink-3', i ? 'pt-2.5' : 'pt-1.5')}>{item.group}</div>}
          <div
            id={`bn-suggestion-menu-item-${i}`} role="option" aria-selected={i === selectedIndex} onMouseDown={(e) => e.preventDefault()} onClick={() => onItemClick?.(item)}
            className="flex h-8 cursor-default items-center gap-2.5 rounded-md px-2 hover:bg-hover aria-selected:bg-active touch:h-11"
          >
            <span className="grid size-4.5 shrink-0 place-items-center text-ink-3">{item.icon}</span>
            <span className="min-w-0 flex-1 truncate">{item.title}</span>
            {item.hint && <span className="max-w-28 shrink-0 truncate text-sm text-ink-4">{item.hint}</span>}
          </div>
        </div>
      ))}
    </div>
  )
}

export type Target = { key: string; title: string; group: string; href: string; page?: string; icon: ReactNode; hint?: string; words: string[] }

/** Everything a page can link to: pages, courses, projects. Recently edited pages come first. */
export function useTargets(own: string): (query: string, limit?: number) => Target[] {
  const t = useT()
  const { data: nodes } = usePageTree()
  const courses = useCourses()
  const projects = useProjects()
  return useMemo(() => {
    const dot = (hue: string) => <span data-hue={hue} className="size-2 rounded-full bg-hue" />
    const all: Target[] = [
      ...[...(nodes ?? [])].filter((n) => n.id !== own && !n.is_template).sort((a, b) => b.updated_at.localeCompare(a.updated_at))
        .map((n) => ({ key: n.id, title: n.title || t.common.untitled, group: t.nav.pages, href: `/p/${n.id}`, page: n.id, icon: <PageGlyph page={n} />, hint: placeName(nodes!, n.parent_id), words: [n.title] })),
      ...courses.filter((c) => !c.archived).map((c) => ({ key: c.id, title: c.title, group: t.nav.courses, href: `/courses/${c.id}`, icon: dot(c.color), hint: c.code, words: [c.title, c.code] })),
      ...projects.filter((p) => p.status === 'active').map((p) => ({ key: p.id, title: p.title, group: t.nav.projects, href: `/${p.kind === 'roadmap' ? 'roadmaps' : 'projects'}/${p.id}`, icon: dot(p.color), words: [p.title] })),
    ]
    return (query, limit = 5) => {
      const count = new Map<string, number>()
      return all.map((x) => [x, match(query, x.words)] as const).filter(([, s]) => s > 0).filter(([x]) => {
        const n = (count.get(x.group) ?? 0) + 1
        count.set(x.group, n)
        return n <= (query ? limit + 3 : limit)
      }).map(([x]) => x)
    }
  }, [nodes, courses, projects, own, t])
}
