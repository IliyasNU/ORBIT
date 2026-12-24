import { LinkToolbarExtension, ShowSelectionExtension, SuggestionMenu } from '@blocknote/core/extensions'
import { type LinkToolbarProps, useActiveStyles, useBlockNoteEditor, useEditorFocus, useExtension, useSelectedBlocks } from '@blocknote/react'
import {
  ArrowClockwise, ArrowCounterClockwise, ArrowSquareOut, CaretDown, CheckCircle, Code, Copy, DotsThree, type Icon, Keyboard, LinkBreak, LinkSimple, PencilSimple, Plus, Swap, TextAlignCenter, TextAlignLeft, TextAlignRight, TextB, TextIndent,
  TextItalic, TextOutdent, TextStrikethrough, TextT, TextUnderline, Trash,
} from '@phosphor-icons/react'
import { type ReactNode, useEffect, useRef, useState } from 'react'
import { inlineUrl, usePageTree } from '@/api/pages'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { toast, Tooltip } from '@/ui'
import { PageGlyph } from '../actions'
import { asAddress } from './doc'
import { fill, pickFiles } from './files'
import { blocksAt, useBlockMenu } from './Handles'
import { COLORS, kindOfBlock, KINDS, turnInto } from './kinds'
import { type AnyEditor, canBeTask, useFollow, useMakeTasks, useScope } from './scope'
import { useTargets } from './Suggest'

const useEditor = () => useBlockNoteEditor() as unknown as AnyEditor
// The text stays selected and the phone keyboard open while a button is pressed.
const stay = (e: { preventDefault(): void }) => e.preventDefault()
const bar = 'flex items-center gap-px rounded-xl bg-raised p-1 shadow-pop'

function Tool({ icon: I, label, shortcut, active, onPress, children, className }: { icon?: Icon; label: string; shortcut?: string; active?: boolean; onPress: () => void; children?: ReactNode; className?: string }) {
  return (
    <Tooltip label={children ? '' : label} shortcut={shortcut} side="top">
      <button
        type="button" aria-label={label} aria-pressed={active} onMouseDown={stay} onClick={onPress}
        className={cx('flex h-7 min-w-7 shrink-0 items-center justify-center gap-1.5 rounded-md text-sm text-ink-2 transition-colors hover:bg-hover hover:text-ink touch:h-11 touch:min-w-11', active && 'bg-active text-ink', className)}
      >
        {I && <I size={16} weight={active ? 'bold' : 'regular'} />}
        {children}
      </button>
    </Tooltip>
  )
}
const Rule = () => <span className="mx-1 h-4 w-px shrink-0 bg-line" />

/** A panel under a button of the toolbar. It lives inside the toolbar, so the editor does not lose its selection. */
function Flyout({ trigger, children, className }: { trigger: (open: boolean, toggle: () => void) => ReactNode; children: (close: () => void) => ReactNode; className?: string }) {
  const [open, setOpen] = useState<'up' | 'down' | null>(null)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const away = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(null) }
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); setOpen(null) } }
    document.addEventListener('pointerdown', away, true)
    document.addEventListener('keydown', key, true)
    return () => { document.removeEventListener('pointerdown', away, true); document.removeEventListener('keydown', key, true) }
  }, [open])
  const toggle = () => setOpen((o) => (o ? null : innerHeight - box.current!.getBoundingClientRect().bottom < 380 ? 'up' : 'down'))
  return (
    <div ref={box} className="relative">
      {trigger(!!open, toggle)}
      {open && <div className={cx('absolute left-0 z-10 animate-in rounded-xl bg-raised p-1 text-base shadow-pop', open === 'up' ? 'bottom-full mb-2' : 'top-full mt-2', className)}>{children(() => setOpen(null))}</div>}
    </div>
  )
}

function KindList({ current, onPick }: { current?: string; onPick: (k: (typeof KINDS)[number]) => void }) {
  const t = useT()
  return KINDS.map((k) => (
    <button key={k.key} type="button" onMouseDown={stay} onClick={() => onPick(k)} className={cx('flex h-8 w-full items-center gap-2.5 rounded-md px-2 text-left hover:bg-hover touch:h-11', current === k.key && 'bg-active')}>
      <k.icon size={16} className="shrink-0 text-ink-3" />
      <span className="flex-1 truncate">{t.pages.kinds[k.key]}</span>
      <span className="text-sm text-ink-4 touch:hidden">{k.typed}</span>
    </button>
  ))
}

/** One field for addresses and for pages, courses and projects of ORBIT. */
export function LinkField({ value = '', onPick, onCancel }: { value?: string; onPick: (href: string, title?: string) => void; onCancel: () => void }) {
  const t = useT()
  const editor = useEditor()
  const [text, setText] = useState(value)
  const [at, setAt] = useState(0)
  const find = useTargets(useScope().id)
  const address = asAddress(text)
  const list = [
    ...(address ? [{ key: 'address', title: t.pages.linkTo(address.replace(/^(https?:\/\/|mailto:)/, '')), href: address, icon: <LinkSimple size={16} />, own: true }] : []),
    ...(address ? [] : find(text, text ? 4 : 2).map((x) => ({ ...x, own: false }))),
  ]
  useEffect(() => {
    const shown = editor.getExtension(ShowSelectionExtension)
    shown?.showSelection(true, 'link')
    return () => shown?.showSelection(false, 'link')
  }, [editor])
  const pick = (x?: (typeof list)[number]) => { if (x) onPick(x.href, x.own ? undefined : x.title) }
  return (
    <div className="w-72 max-w-full touch:w-full">
      <input
        autoFocus value={text} placeholder={t.pages.linkField} aria-label={t.pages.linkField} onChange={(e) => { setText(e.target.value); setAt(0) }} onFocus={(e) => e.target.select()}
        onKeyDown={(e) => {
          e.stopPropagation()
          if (e.key === 'Enter') { e.preventDefault(); pick(list[at]) }
          else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (list.length) setAt((at + (e.key === 'ArrowDown' ? 1 : list.length - 1)) % list.length) }
          else if (e.key === 'Escape') { e.preventDefault(); onCancel() }
        }}
        className="h-9 w-full bg-transparent px-2"
      />
      {list.length > 0 && (
        <div className="border-t border-line pt-1">
          {list.map((x, i) => (
            <button key={x.key} type="button" onMouseDown={stay} onClick={() => pick(x)} onPointerMove={() => setAt(i)} className={cx('flex h-8 w-full items-center gap-2.5 rounded-md px-2 text-left touch:h-11', i === at && 'bg-hover')}>
              <span className="grid size-4.5 shrink-0 place-items-center text-ink-3">{x.icon}</span><span className="truncate">{x.title}</span>
            </button>
          ))}
        </div>
      )}
      {!list.length && text.trim() && <div className="border-t border-line px-2 py-2 text-ink-3">{t.pages.nothingFound}</div>}
    </div>
  )
}

const STYLES = [['bold', TextB, 'mod+B'], ['italic', TextItalic, 'mod+I'], ['underline', TextUnderline, 'mod+U'], ['strike', TextStrikethrough, 'mod+shift+S'], ['code', Code, 'mod+E']] as const
const named = (name: (typeof STYLES)[number][0]) => (name === 'code' ? 'codeStyle' : name)

/** Appears over selected text and pictures. */
export function Toolbar() {
  const t = useT()
  const editor = useEditor()
  const blocks = useSelectedBlocks(editor)
  const styles = useActiveStyles(editor) as Record<string, unknown>
  const makeTasks = useMakeTasks(editor)
  const menu = useBlockMenu()
  const one = blocks.length === 1 ? blocks[0]! : undefined
  if (one && 'url' in one.props) return one.props.url ? <FileTools key={one.id} block={one as never} /> : null
  const texts = blocks.filter((b) => kindOfBlock(b.type, b.props.level))
  const table = one?.type === 'table'
  if (!texts.length && !table) return null
  const kind = texts[0] && kindOfBlock(texts[0].type, texts[0].props.level)
  const plain = texts.length > 0 && texts.every((b) => b.type === 'codeBlock')
  const ids = texts.map((b) => b.id)
  const lines = texts.filter(canBeTask).map((b) => b.id)
  const paint = (key: 'textColor' | 'backgroundColor', value: string) => (value === 'default' ? editor.removeStyles({ [key]: value }) : editor.addStyles({ [key]: value }))
  return (
    <div role="toolbar" aria-label={t.pages.formatting} className={cx(bar, 'animate-in')}>
      {kind && (
        <Flyout className="w-60" trigger={(open, toggle) => <Tool label={t.pages.turnInto} active={open} onPress={toggle} className="px-2">{texts.length === 1 ? t.pages.kinds[kind.key] : t.pages.turnInto}<CaretDown size={10} weight="bold" className="text-ink-4" /></Tool>}>
          {(close) => <KindList current={texts.length === 1 ? kind.key : undefined} onPick={(k) => { turnInto(editor, ids, k); close() }} />}
        </Flyout>
      )}
      {!plain && (
        <>
          {kind && <Rule />}
          {STYLES.map(([name, I, keys]) => <Tool key={name} icon={I} label={t.pages[named(name)]} shortcut={keys} active={!!styles[name]} onPress={() => editor.toggleStyles({ [name]: true })} />)}
          <Flyout trigger={(open, toggle) => <Tool icon={LinkSimple} label={t.pages.addLink} shortcut="mod+K" active={open || !!editor.getSelectedLinkUrl()} onPress={toggle} />}>
            {(close) => <LinkField value={editor.getSelectedLinkUrl()} onCancel={() => { close(); editor.focus() }} onPick={(href) => { close(); editor.focus(); editor.createLink(href) }} />}
          </Flyout>
          <Flyout className="w-61 p-2" trigger={(open, toggle) => (
            <Tool label={t.common.color} active={open} onPress={toggle}>
              <span data-hue={COLORS.find(([n]) => n === styles.textColor)?.[1]} className={cx('text-base font-semibold leading-none', styles.textColor ? 'text-hue-ink' : 'text-ink-2')}>A</span>
            </Tool>
          )}>
            {() => ([['textColor', t.pages.textColor], ['backgroundColor', t.pages.background]] as const).map(([key, label]) => (
              <div key={key} className="not-first:mt-2">
                <div className="px-1 pb-1 text-xs text-ink-3">{label}</div>
                <div className="flex">
                  {[['default', null] as const, ...COLORS].map(([name, hue]) => (
                    <button
                      key={name} type="button" data-hue={hue ?? undefined} aria-label={hue ? t.hues[hue] : key === 'textColor' ? t.pages.usual : t.pages.noBackground} title={hue ? t.hues[hue] : undefined} aria-pressed={(styles[key] ?? 'default') === name}
                      onMouseDown={stay} onClick={() => paint(key, name)} className={cx('grid size-6 place-items-center rounded-md hover:bg-hover', (styles[key] ?? 'default') === name && 'bg-active')}
                    >
                      {key === 'textColor' ? <span className={cx('font-semibold', hue ? 'text-hue-ink' : 'text-ink')}>A</span> : <span className={cx('size-4 rounded-sm shadow-[inset_0_0_0_1px_var(--line-strong)]', hue && 'bg-hue-soft shadow-[inset_0_0_0_1px_var(--hue-line)]')} />}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </Flyout>
        </>
      )}
      {!table && lines.length > 0 && (
        <>
          <Rule />
          <Tool label={lines.length > 1 ? t.pages.makeTasks : t.pages.makeTask} onPress={() => void makeTasks(lines)} className="px-2"><CheckCircle size={16} />{lines.length > 1 ? t.pages.makeTasks : t.pages.makeTask}</Tool>
        </>
      )}
      {!table && <Tool icon={DotsThree} label={t.common.more} onPress={() => { const r = getSelection()?.rangeCount ? getSelection()!.getRangeAt(0).getBoundingClientRect() : null; if (r) menu(blocksAt(editor), r.left, r.bottom + 4) }} />}
    </div>
  )
}

function FileTools({ block }: { block: { id: string; type: string; props: { url: string; name: string; caption: string; textAlignment?: string } } }) {
  const t = useT()
  const editor = useEditor()
  const image = block.type === 'image'
  const set = (props: object) => editor.updateBlock(block.id, { props })
  const [field, setField] = useState<'caption' | 'name' | null>(null)
  if (field) {
    const save = (e: { currentTarget: HTMLInputElement }) => { if (e.currentTarget.value.trim() !== block.props[field]) set({ [field]: e.currentTarget.value.trim() }) }
    return (
      <div className={bar}>
        <input
          autoFocus defaultValue={block.props[field]} placeholder={field === 'caption' ? t.pages.caption : t.pages.fileName} aria-label={field === 'caption' ? t.pages.caption : t.pages.fileName} className="h-7 w-72 bg-transparent px-2"
          onBlur={(e) => { save(e); setField(null) }} onKeyDown={(e) => { e.stopPropagation(); if (e.key === 'Enter' || e.key === 'Escape') { if (e.key === 'Enter') save(e); setField(null); editor.focus() } }}
        />
      </div>
    )
  }
  return (
    <div role="toolbar" aria-label={t.pages.formatting} className={cx(bar, 'animate-in')}>
      {image && <Tool label={t.pages.caption} onPress={() => setField('caption')} className="px-2">{t.pages.caption}</Tool>}
      {block.type === 'file' && <Tool icon={PencilSimple} label={t.pages.fileName} onPress={() => setField('name')} />}
      {image && ([['left', TextAlignLeft, 'alignLeft'], ['center', TextAlignCenter, 'alignCenter'], ['right', TextAlignRight, 'alignRight']] as const).map(([side, I, key]) => (
        <Tool key={side} icon={I} label={t.pages[key]} active={(block.props.textAlignment ?? 'left') === side} onPress={() => set({ textAlignment: side })} />
      ))}
      <Rule />
      <Tool icon={Swap} label={t.pages.replace} onPress={() => pickFiles(image ? 'image' : 'file', ([file]) => file && void fill(editor, block.id, file))} />
      <Tool icon={ArrowSquareOut} label={t.pages.openFile} onPress={() => window.open(inlineUrl(block.props.url), '_blank', 'noopener')} />
      <Tool icon={Trash} label={t.common.delete} onPress={() => editor.removeBlocks([block.id])} />
    </div>
  )
}

/** Where a link leads and what can be done with it. */
export function LinkBar({ url, text, range, setToolbarOpen, setToolbarPositionFrozen }: LinkToolbarProps) {
  const t = useT()
  const editor = useEditor()
  const follow = useFollow()
  const links = useExtension(LinkToolbarExtension, { editor })
  const { data: nodes } = usePageTree()
  const [editing, setEditing] = useState(false)
  const edit = (on: boolean) => { setEditing(on); setToolbarPositionFrozen?.(on); if (!on) setToolbarOpen?.(false) }
  if (editing) return <div className="animate-in rounded-xl bg-raised p-1 text-base shadow-pop"><LinkField value={url} onCancel={() => { edit(false); editor.focus() }} onPick={(href) => { links.editLink(href, text, range.from); edit(false); editor.focus() }} /></div>
  const inner = url.startsWith('/') || url.startsWith(`${location.origin}/`)
  const page = inner ? nodes?.find((n) => url.includes(`/p/${n.id}`)) : undefined
  return (
    <div className={cx(bar, 'animate-in')}>
      <Tool label={t.common.open} onPress={() => follow(url)} className="max-w-64 px-2">
        {page ? <PageGlyph page={page} className="text-ink-3" /> : <ArrowSquareOut size={15} className="shrink-0 text-ink-3" />}
        <span className="truncate">{page ? page.title || t.common.untitled : inner ? t.common.open : url.replace(/^(https?:\/\/(www\.)?|mailto:)/, '')}</span>
      </Tool>
      <Rule />
      <Tool icon={Copy} label={t.pages.copyLink} onPress={() => void navigator.clipboard.writeText(url.startsWith('/') ? location.origin + url : url).then(() => toast.show(t.common.copied))} />
      <Tool icon={PencilSimple} label={t.pages.editLink} onPress={() => edit(true)} />
      <Tool icon={LinkBreak} label={t.pages.removeLink} onPress={() => { links.deleteLink(range.from); setToolbarOpen?.(false) }} />
    </div>
  )
}

/** On phones everything sits in one strip above the keyboard. */
export function TouchBar() {
  const t = useT()
  const editor = useEditor()
  const focused = useEditorFocus({ includeEditorUI: true }, editor)
  const [panel, setPanel] = useState<'kinds' | 'link' | null>(null)
  const [lift, setLift] = useState(0)
  useEffect(() => {
    const view = window.visualViewport
    if (!view) return
    const measure = () => setLift(Math.max(0, Math.round(innerHeight - view.height - view.offsetTop)))
    measure()
    view.addEventListener('resize', measure)
    view.addEventListener('scroll', measure)
    return () => { view.removeEventListener('resize', measure); view.removeEventListener('scroll', measure) }
  }, [])
  useEffect(() => { if (!focused) setPanel(null) }, [focused])
  if (!focused) return null
  return <TouchStrip editor={editor} panel={panel} setPanel={setPanel} lift={lift} label={t.pages.formatting} />
}

function TouchStrip({ editor, panel, setPanel, lift, label }: { editor: AnyEditor; panel: 'kinds' | 'link' | null; setPanel: (p: 'kinds' | 'link' | null) => void; lift: number; label: string }) {
  const t = useT()
  const styles = useActiveStyles(editor) as Record<string, unknown>
  const [block] = useSelectedBlocks(editor)
  const makeTasks = useMakeTasks(editor)
  const menu = useBlockMenu()
  const ids = () => blocksAt(editor)
  const kind = block && kindOfBlock(block.type, block.props.level)
  const plus = () => {
    if (!block) return
    const target = block.type === 'paragraph' && Array.isArray(block.content) && !block.content.length ? block : editor.insertBlocks([{ type: 'paragraph' }], block, 'after')[0]!
    editor.setTextCursorPosition(target)
    editor.getExtension(SuggestionMenu)?.openSuggestionMenu('/')
  }
  return (
    <div className="fixed inset-x-0 z-50 border-t border-line bg-raised" style={{ bottom: lift }}>
      {panel && (
        <div className="scroll-area max-h-64 animate-in border-b border-line p-1.5">
          {panel === 'kinds' ? <KindList current={kind?.key} onPick={(k) => { turnInto(editor, ids(), k); setPanel(null) }} />
            : <LinkField value={editor.getSelectedLinkUrl()} onCancel={() => { setPanel(null); editor.focus() }} onPick={(href, title) => { setPanel(null); editor.focus(); editor.createLink(href, editor.getSelectedText() ? undefined : title ?? href) }} />}
        </div>
      )}
      <div role="toolbar" aria-label={label} className="no-scrollbar flex items-center gap-0.5 overflow-x-auto px-1.5 pb-[max(2px,env(safe-area-inset-bottom))] pt-0.5">
        <Tool icon={Plus} label={t.pages.insert} onPress={plus} />
        <Tool icon={kind?.icon ?? TextT} label={t.pages.turnInto} active={panel === 'kinds'} onPress={() => setPanel(panel === 'kinds' ? null : 'kinds')} />
        <Tool icon={CheckCircle} label={t.pages.makeTask} onPress={() => void makeTasks(ids())} />
        <Rule />
        {STYLES.slice(0, 2).map(([name, I]) => <Tool key={name} icon={I} label={t.pages[named(name)]} active={!!styles[name]} onPress={() => editor.toggleStyles({ [name]: true })} />)}
        <Tool icon={LinkSimple} label={t.pages.addLink} active={panel === 'link'} onPress={() => setPanel(panel === 'link' ? null : 'link')} />
        <Tool icon={TextOutdent} label={t.pages.outdent} onPress={() => { if (editor.canUnnestBlock()) editor.unnestBlock() }} />
        <Tool icon={TextIndent} label={t.pages.indent} onPress={() => { if (editor.canNestBlock()) editor.nestBlock() }} />
        <Rule />
        <Tool icon={ArrowCounterClockwise} label={t.common.undo} onPress={() => editor.undo()} />
        <Tool icon={ArrowClockwise} label={t.pages.redo} onPress={() => editor.redo()} />
        <Tool icon={DotsThree} label={t.common.more} onPress={() => { const at = ids(); menu(at, 16, innerHeight - lift - 60) }} />
        <Tool icon={Keyboard} label={t.pages.hideKeyboard} onPress={() => editor.blur()} />
      </div>
    </div>
  )
}
