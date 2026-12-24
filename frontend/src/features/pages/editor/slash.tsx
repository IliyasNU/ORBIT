import { insertOrUpdateBlockForSlashMenu } from '@blocknote/core'
import { SuggestionMenu } from '@blocknote/core/extensions'
import { CalendarBlank, FilePlus, type Icon, Image, LinkSimple, ListChecks, MathOperations, Minus, Paperclip, Plus, SquaresFour, Table } from '@phosphor-icons/react'
import { useNavigate } from 'react-router'
import { createPage } from '@/api/pages'
import { useT } from '@/i18n'
import { pages as en } from '@/i18n/en/pages'
import { pages as ru } from '@/i18n/ru/pages'
import { useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import { match, toast } from '@/ui'
import { textOf, otherLayout } from './doc'
import { insertFiles, pickFiles } from './files'
import { KINDS } from './kinds'
import { insertFormula } from './math'
import { type AnyEditor, useScope } from './scope'
import { type Suggestion, type Target, useTargets } from './Suggest'

type Entry = Suggestion & { words: string[] }

/** Finds an entry by its name in either language, by the usual short words, and in the wrong keyboard layout. */
export const search = <T extends { words: string[] }>(items: T[], query: string): T[] => {
  const rank = (q: string) => items.map((x) => [x, match(q, x.words)] as const).filter(([, s]) => s > 0).sort((a, b) => b[1] - a[1]).map(([x]) => x)
  if (!query.trim()) return items
  const hits = rank(query)
  return hits.length ? hits : rank(otherLayout(query))
}

const MORE: Record<string, string> = {
  paragraph: 'text plain абзац', h1: 'h1 title #', h2: 'h2 ##', h3: 'h3 ###', check: 'todo checkbox check галочка чек-лист []', bullet: 'ul bullet точки -', number: 'ol numbered 1.', toggle: 'accordion collapse спойлер',
  quote: 'blockquote >', callout: 'info note important важно заметка совет', code: 'snippet ``` программа', subpage: 'page страница подстраница child', database: 'database db база board kanban доска календарь', tasks: 'tasks задачи дела live',
  formula: 'math latex tex katex equation уравнение матан физика $ $$', pageLink: 'link ссылка [[ @', image: 'picture photo фото изображение img', file: 'attachment pdf вложение документ', table: 'grid таблица', divider: 'hr line линия ---', date: 'today now сегодня число',
}

const insert = (editor: AnyEditor, block: object) => insertOrUpdateBlockForSlashMenu(editor, block as never)

/** What "/" offers: things of ORBIT first, then kinds of text, then the rest. */
export function useSlash(editor: AnyEditor) {
  const t = useT()
  const nav = useNavigate()
  const f = useFormat()
  const today = useToday()
  const scope = useScope()
  const context = { course_id: scope.course_id, project_id: scope.project_id }

  const child = async (kind: 'page' | 'database') => {
    try {
      const page = await createPage({ parent_id: scope.id, kind, ...context })
      insert(editor, { type: 'pageLink', props: { pageId: page.id, title: page.title } })
      nav(`/p/${page.id}`, { state: { fresh: true } })
    } catch (error) { toast.error(error) }
  }
  const cells = ['', '', '']
  const entry = (group: string, key: keyof typeof t.pages.blocksOf, I: Icon, run: () => void, hint?: string): Entry =>
    ({ key, title: t.pages.blocksOf[key], group, icon: <I size={17} />, hint, run, words: [t.pages.blocksOf[key], ru.pages.blocksOf[key], en.pages.blocksOf[key], MORE[key] ?? ''] })
  const { live, text, insert: rest } = t.pages.groups

  const all: Entry[] = [
    entry(live, 'subpage', FilePlus, () => void child('page')),
    entry(live, 'tasks', ListChecks, () => insert(editor, { type: 'taskView', props: { scope: scope.course_id ? 'course' : scope.project_id ? 'project' : 'today' } })),
    entry(live, 'database', SquaresFour, () => void child('database')),
    entry(live, 'pageLink', LinkSimple, () => editor.getExtension(SuggestionMenu)?.openSuggestionMenu('[['), '[['),
    ...KINDS.map((k): Entry => ({
      key: k.key, title: t.pages.kinds[k.key], group: text, icon: <k.icon size={17} />, hint: k.typed, words: [t.pages.kinds[k.key], ru.pages.kinds[k.key], en.pages.kinds[k.key], MORE[k.key] ?? ''],
      run: () => insert(editor, { type: k.type, ...('props' in k && { props: k.props }) }),
    })),
    entry(rest, 'image', Image, () => pickFiles('image', (files) => void insertFiles(editor, files))),
    entry(rest, 'file', Paperclip, () => pickFiles('file', (files) => void insertFiles(editor, files))),
    entry(rest, 'table', Table, () => insert(editor, { type: 'table', content: { type: 'tableContent', headerRows: 1, rows: [{ cells }, { cells }, { cells }] } })),
    entry(rest, 'formula', MathOperations, () => insertFormula(editor.prosemirrorView), '$x$'),
    entry(rest, 'divider', Minus, () => insert(editor, { type: 'divider' }), '---'),
    entry(rest, 'date', CalendarBlank, () => editor.insertInlineContent([{ type: 'text', text: f.day(today), styles: {} }], { updateSelection: true }), f.dayShort(today)),
  ]
  return async (query: string): Promise<Suggestion[]> => search(all, query)
}

/** What "@" and "[[" offer: everything a page can link to, and a new page with the typed name. */
export function useMentions(editor: AnyEditor) {
  const t = useT()
  const scope = useScope()
  const find = useTargets(scope.id)
  const put = (x: Pick<Target, 'title' | 'href' | 'page'>) => {
    const { block } = editor.getTextCursorPosition()
    // Alone on its line a page becomes a block with a live title, inside a sentence it is a link.
    if (x.page && block.type === 'paragraph' && !textOf(block.content).trim()) insert(editor, { type: 'pageLink', props: { pageId: x.page, title: x.title } })
    else editor.insertInlineContent([{ type: 'link', href: x.href, content: x.title }, { type: 'text', text: ' ', styles: {} }] as never, { updateSelection: true })
  }
  const add = async (title: string) => {
    try {
      const page = await createPage({ title, parent_id: scope.id, course_id: scope.course_id, project_id: scope.project_id })
      put({ title, href: `/p/${page.id}`, page: page.id })
    } catch (error) { toast.error(error) }
  }
  return async (query: string): Promise<Suggestion[]> => {
    const hits = find(query)
    const found = hits.length || !query ? hits : find(otherLayout(query))
    return [
      ...found.map((x) => ({ key: x.key, title: x.title, group: x.group, icon: x.icon, hint: x.hint, run: () => put(x) })),
      ...(query.trim() ? [{ key: 'new', title: t.pages.createNamed(query.trim()), group: found.length ? ' ' : '', icon: <Plus size={16} />, run: () => void add(query.trim()) }] : []),
    ]
  }
}
