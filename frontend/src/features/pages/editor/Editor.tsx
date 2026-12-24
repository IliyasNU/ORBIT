import './editor.css'
import { FilePanelExtension, FormattingToolbarExtension, SuggestionMenu } from '@blocknote/core/extensions'
import { en as enText, ru as ruText } from '@blocknote/core/locales'
import {
  BlockNoteViewRaw, ComponentsContext, FormattingToolbarController, LinkToolbarController, SuggestionMenuController, TableHandlesController, useCreateBlockNote, useExtension, useExtensionState,
} from '@blocknote/react'
import { type KeyboardEvent, useCallback, useEffect, useMemo, useRef } from 'react'
import { type Doc, inlineUrl, type PageOut, uploadFile } from '@/api/pages'
import { type Locale, t as dictionary, useLocale, useT } from '@/i18n'
import { useMediaQuery } from '@/lib/media'
import { Button, toast } from '@/ui'
import { beganWriting, enterTitle, openEditor } from '../bus'
import type { Saver } from '../saver'
import { saverOf, useSaveState } from '../savers'
import { schema } from './blocks'
import { fit, textOf, tidy } from './doc'
import { fill, pickFiles } from './files'
import { BlockMenuProvider, blocksAt, Handles, useBlockMenu } from './Handles'
import { paintCode } from './highlight'
import { kit } from './kit'
import { mathExtension } from './math'
import { type AnyEditor, type PageScope, ScopeContext, useFollow } from './scope'
import { useMentions, useSlash } from './slash'
import { Suggest, type Suggestion } from './Suggest'
import { TaskLines } from './TaskLines'
import { LinkBar, Toolbar, TouchBar } from './Toolbar'

/** Everything about the text itself, the same for writing and for reading an earlier version. */
function useDocument(locale: Locale, initial: Doc, follow: (href: string, away?: boolean) => void, writing: boolean) {
  const { pages: p } = dictionary()
  const words = locale === 'ru' ? ruText : enText
  return useCreateBlockNote({
    extensions: [mathExtension()], schema, animations: false, defaultStyles: false, domAttributes: { editor: { 'aria-label': p.text } }, trailingBlock: writing, tabBehavior: 'prefer-indent',
    initialContent: initial.length ? (initial as never) : undefined,
    dictionary: { ...words, toggle_blocks: { ...words.toggle_blocks, add_block_button: p.toggleEmpty, toggle_button: p.toggle }, file_blocks: { ...words.file_blocks, add_button_text: { ...words.file_blocks.add_button_text, image: p.addImage, file: p.chooseFile } } },
    placeholders: {
      default: p.placeholder, emptyDocument: p.placeholder, heading: p.placeholderHeading, bulletListItem: p.placeholderList, numberedListItem: p.placeholderList, checkListItem: p.placeholderList,
      toggleListItem: p.placeholderToggle, quote: p.placeholderQuote, callout: p.placeholderCallout,
    },
    tables: { headers: true, splitCells: false, cellBackgroundColor: false, cellTextColor: false },
    dropCursor: { color: 'var(--ink)', width: 2 },
    sideMenu: { hoverMargin: 72 },
    links: {
      isValidLink: (href) => href.startsWith('/') || /^(https?|mailto|tel):/i.test(href),
      onClick: (event) => {
        const href = (event.target as HTMLElement).closest('a')?.getAttribute('href')
        if (href) follow(href, event.metaKey || event.ctrlKey)
        return true
      },
    },
    resolveFileUrl: async (url) => inlineUrl(url),
    uploadFile: async (file) => {
      try {
        const { url, name } = await uploadFile(file)
        return { props: { url, name } }
      } catch (error) { toast.error(error); throw error }
    },
    pasteHandler: ({ event, editor, defaultPasteHandler }) => {
      const text = event.clipboardData?.getData('text/plain').trim() ?? ''
      // An address pasted over selected words turns them into a link.
      if (/^https?:\/\/\S+$/.test(text) && editor.getSelectedText()) { editor.createLink(text); return true }
      const page = new RegExp(`^${location.origin}(/p/[\\w-]{36})$`).exec(text)?.[1]
      if (page) { editor.insertInlineContent([{ type: 'link', href: page, content: text }]); return true }
      return defaultPasteHandler({ plainTextAsMarkdown: true, prioritizeMarkdownOverHTML: true })
    },
  }, [])
}

// Every colour comes from the variables of the app, so the library's own schemes never matter.
const off = { formattingToolbar: false, linkToolbar: false, slashMenu: false, sideMenu: false, filePanel: false, tableHandles: false, emojiPicker: false, comments: false } as const

export default function Editor({ page }: { page: PageOut }) {
  const locale = useLocale()
  return <Writing key={`${page.id} ${locale}`} page={page} locale={locale} />
}

function Writing({ page, locale }: { page: PageOut; locale: Locale }) {
  const saver = saverOf(page)
  const follow = useFollow()
  // The same page may still be open in an editor that is about to go, for example when the language changes.
  const initial = useMemo(() => { saver.persist(); return fit(saver.content) }, [saver])
  const editor = useDocument(locale, initial, follow, true) as unknown as AnyEditor
  const { id, course_id, project_id } = page
  const scope = useMemo<PageScope>(() => ({ id, course_id, project_id, readOnly: false }), [id, course_id, project_id])

  const put = useCallback((doc: Doc) => { editor.replaceBlocks(editor.document, (doc.length ? fit(doc) : [{ type: 'paragraph' }]) as never) }, [editor])
  useEffect(() => {
    saver.source = () => tidy(editor.document as unknown as Doc)
    paintCode()
    const gone = openEditor(id, {
      put,
      enter(text, typed) {
        const first = editor.document[0]!
        const start = text ? editor.insertBlocks([{ type: 'paragraph', content: text }], first, 'before')[0]! : first
        editor.setTextCursorPosition(start, 'start')
        editor.focus()
        if (!typed) return
        const [line, ...more] = typed.split('\n')
        editor.insertInlineContent(line!)
        if (more.length) editor.setTextCursorPosition(editor.insertBlocks(more.map((x) => (/^[-*] /.test(x) ? { type: 'bulletListItem', content: x.slice(2) } : { type: 'paragraph', content: x })) as never, start, 'after').at(-1)!, 'end')
      },
    })
    return () => { gone(); saver.detach() }
  }, [editor, saver, id, put])
  // Written in another window while this one was idle.
  // biome-ignore lint: only a new version matters
  useEffect(() => { if (saver.adopt(page)) put(page.content) }, [page.version])

  return (
    <ScopeContext.Provider value={scope}>
      <Conflict saver={saver} put={put} focus={() => editor.focus()} />
      <ComponentsContext.Provider value={kit}>
        <BlockMenuProvider editor={editor}>
          <Surface editor={editor} page={id} onChange={() => { saver.edited(); beganWriting(id); paintCode() }} />
        </BlockMenuProvider>
      </ComponentsContext.Provider>
      {/* The empty space below the text belongs to the text. */}
      {/* biome-ignore lint: the same is possible with the arrow keys */}
      <div aria-hidden className="min-h-20 cursor-text print:hidden" onClick={() => {
        const last = editor.document[editor.document.length - 1]!
        const target = last.type === 'paragraph' && !textOf(last.content) ? last : editor.insertBlocks([{ type: 'paragraph' }], last, 'after')[0]!
        editor.setTextCursorPosition(target, 'end')
        editor.focus()
      }} />
    </ScopeContext.Provider>
  )
}

const afterWord = (text: string) => /[\p{L}\d]$/u.test(text)

function Surface({ editor, page, onChange }: { editor: AnyEditor; page: string; onChange: () => void }) {
  const t = useT()
  const touch = useMediaQuery('(hover: none)')
  const slash = useSlash(editor)
  const mentions = useMentions(editor)
  const menu = useBlockMenu()
  const run = useCallback((item: Suggestion) => item.run(), [])
  // Getters of the menus change with every new list of tasks or pages; the menus themselves keep one function.
  const latest = useRef({ slash, mentions })
  latest.current = { slash, mentions }
  const getSlash = useCallback((q: string) => latest.current.slash(q), [])
  const getMentions = useCallback((q: string) => latest.current.mentions(q), [])

  const keys = (e: KeyboardEvent) => {
    const view = editor.prosemirrorView
    if (!view.dom.contains(e.target as Node) || editor.getExtension(SuggestionMenu)?.shown()) return
    const { selection } = view.state
    if ((e.metaKey || e.ctrlKey) && e.code === 'Slash') {
      e.preventDefault()
      const at = view.coordsAtPos(selection.from)
      menu(blocksAt(editor), at.left, at.bottom + 4)
      return
    }
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
      const { block } = editor.getTextCursorPosition()
      const box = block.type === 'checkListItem' && view.dom.querySelector<HTMLInputElement>(`[data-id="${block.id}"] input[type=checkbox]`)
      if (box) { e.preventDefault(); e.stopPropagation(); box.click() }
      return
    }
    if (!selection.empty || (e.key !== 'ArrowUp' && e.key !== 'Backspace')) return
    const { block } = editor.getTextCursorPosition()
    if (block.id !== editor.document[0]?.id) return
    if (e.key === 'ArrowUp' && view.endOfTextblock('up')) { e.preventDefault(); enterTitle(page) }
    if (e.key === 'Backspace' && block.type === 'paragraph' && !textOf(block.content) && !block.children.length) {
      e.preventDefault()
      if (editor.document.length > 1) editor.removeBlocks([block.id])
      enterTitle(page)
    }
  }
  // biome-ignore lint: prosemirror's transaction type stays inside the library
  const allowed = (tr: any) => { const at = tr.selection.$from; return at.parent.type.name !== 'codeBlock' && !afterWord(at.parent.textBetween(0, at.parentOffset, undefined, ' ')) }
  // biome-ignore lint: as above
  const outside = (tr: any) => { const at = tr.selection.$from; for (let d = at.depth; d > 0; d--) if (/^table|codeBlock/.test(at.node(d).type.name)) return false; return allowed(tr) }

  return (
    <BlockNoteViewRaw editor={editor} theme="light" className="page-editor" onChange={onChange} onKeyDownCapture={keys} aria-label={t.nav.pages} {...off}>
      <SuggestionMenuController triggerCharacter="/" getItems={getSlash} suggestionMenuComponent={Suggest} onItemClick={run} shouldOpen={outside} />
      <SuggestionMenuController triggerCharacter="@" getItems={getMentions} suggestionMenuComponent={Suggest} onItemClick={run} shouldOpen={allowed} />
      <SuggestionMenuController triggerCharacter="[[" getItems={getMentions} suggestionMenuComponent={Suggest} onItemClick={run} shouldOpen={allowed} />
      {touch ? <TouchBar /> : <><FormattingToolbarController formattingToolbar={Toolbar} /><Handles /><LinkShortcut editor={editor} /></>}
      <LinkToolbarController linkToolbar={LinkBar} />
      <TableHandlesController />
      <FilePrompt editor={editor} />
      <TaskLines editor={editor} />
    </BlockNoteViewRaw>
  )
}

/** Mod+K on selected words opens the link field of the toolbar. */
function LinkShortcut({ editor }: { editor: AnyEditor }) {
  const t = useT()
  const shown = useExtensionState(FormattingToolbarExtension, { editor })
  useEffect(() => {
    if (!shown) return
    const key = (e: globalThis.KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey) || e.code !== 'KeyK' || !editor.isFocused()) return
      e.preventDefault()
      e.stopPropagation()
      document.querySelector<HTMLElement>(`.page-editor [role=toolbar] [aria-label="${t.pages.addLink}"]`)?.click()
    }
    window.addEventListener('keydown', key, true)
    return () => window.removeEventListener('keydown', key, true)
  }, [shown, editor, t])
  return null
}

/** An empty picture asks for a file at once instead of showing a panel with a button. */
function FilePrompt({ editor }: { editor: AnyEditor }) {
  const panel = useExtension(FilePanelExtension, { editor })
  const id = useExtensionState(FilePanelExtension, { editor }) as string | undefined
  useEffect(() => {
    if (!id) return
    panel.closeMenu()
    pickFiles(editor.getBlock(id)?.type === 'image' ? 'image' : 'file', ([file]) => file && void fill(editor, id, file))
  }, [id, panel, editor])
  return null
}

function Conflict({ saver, put, focus }: { saver: Saver; put: (doc: Doc) => void; focus: () => void }) {
  const t = useT()
  if (useSaveState(saver) !== 'conflict') return null
  const theirs = () => {
    const taken = saver.takeTheirs()
    if (!taken) return
    put(taken.theirs.content)
    focus()
    const { mine } = taken
    if (mine) toast.undo(t.pages.tookTheirs, () => { put(mine); saver.write(mine) })
  }
  const mine = () => {
    const other = saver.theirs?.content
    saver.keepMine()
    focus()
    toast.undo(t.pages.keptMine, () => { if (other) { put(other); saver.write(other) } })
  }
  return (
    <div role="alert" className="sticky top-0 z-30 -mx-3 mb-3 flex animate-in flex-wrap items-center gap-x-3 gap-y-2 rounded-lg bg-raised px-3 py-2.5 shadow-pop">
      <div className="min-w-50 flex-1"><div className="font-medium">{t.pages.conflict}</div><div className="text-sm text-ink-2">{t.pages.conflictText}</div></div>
      <div className="flex gap-1.5">
        <Button size="sm" variant="ghost" onClick={theirs}>{t.pages.takeTheirs}</Button>
        <Button size="sm" variant="primary" onClick={mine}>{t.pages.keepMine}</Button>
      </div>
    </div>
  )
}

/** A text that is only read: an earlier version of a page or a template. */
export function Reader({ doc }: { doc: Doc }) {
  const locale = useLocale()
  const follow = useFollow()
  const editor = useDocument(locale, useMemo(() => fit(doc), [doc]), follow, false)
  useEffect(paintCode, [])
  return (
    <ScopeContext.Provider value={{ id: '', course_id: null, project_id: null, readOnly: true }}>
      <BlockNoteViewRaw editor={editor} editable={false} theme="light" className="page-editor" {...off} />
    </ScopeContext.Provider>
  )
}
