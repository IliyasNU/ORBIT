import { useEffect, useLayoutEffect, useRef, useState } from 'react'

const HOST = '[data-full],button,a,[role=button],[role=gridcell],[role=option],[role=menuitem],[role=menuitemradio],[role=menuitemcheckbox],li'

export function isCut(el: Element): boolean {
  const s = getComputedStyle(el)
  if (s.textOverflow === 'ellipsis' && el.scrollWidth > el.clientWidth + 1) return true
  return !!s.webkitLineClamp && s.webkitLineClamp !== 'none' && el.scrollHeight > el.clientHeight + 1
}

const plain = (text: string | null) => (text ?? '').replace(/\s+/g, ' ').trim()

/** What a person cannot read at this place, or null when everything is there. `data-full` names it where the screen shows a shorter name. */
export function hiddenText(target: Element): { host: Element; text: string } | null {
  const near = target.closest(HOST)
  const inside = near ? [...near.querySelectorAll('*')] : []
  const host = near && inside.length <= 40 ? near : target
  const full = host.closest<HTMLElement>('[data-full]')?.dataset.full
  const parts = host === near ? [host, ...inside] : [host]
  const cut = parts.filter((el) => el.namespaceURI?.endsWith('xhtml') && isCut(el))
  if (full) return cut.length || !plain(host.textContent).includes(plain(full.split('\n')[0]!)) ? { host, text: full } : null
  if (host.closest('[title]')) return null
  const text = cut.map((el) => plain(el.textContent)).filter((x, i, all) => x && !all.slice(0, i).some((y) => y.includes(x))).join('\n')
  return text ? { host, text } : null
}

/** Names that do not fit are shown in full under the pointer or the keyboard focus, everywhere and without a word in the components. */
export function FullText() {
  const [shown, setShown] = useState<{ text: string; box: DOMRect } | null>(null)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    let timer = 0
    let over: Element | null = null
    const hide = () => { window.clearTimeout(timer); over = null; setShown(null) }
    const ask = (target: EventTarget | null) => {
      if (!(target instanceof Element)) return
      const place = target.closest(HOST) ?? target
      if (place === over) return
      hide()
      over = place
      timer = window.setTimeout(() => { const found = place.isConnected ? hiddenText(target) : null; if (found) setShown({ text: found.text, box: found.host.getBoundingClientRect() }) }, 450)
    }
    const move = (e: PointerEvent) => { if (e.pointerType === 'mouse' && !e.buttons) ask(e.target) }
    const focus = (e: FocusEvent) => { if (e.target instanceof Element && e.target.matches(':focus-visible') && !e.target.matches('input,textarea,[contenteditable]')) ask(e.target) }
    const on = [['pointerdown', hide], ['keydown', hide], ['scroll', hide], ['wheel', hide], ['blur', hide]] as const
    document.addEventListener('pointerover', move, true)
    document.addEventListener('focusin', focus)
    document.documentElement.addEventListener('pointerleave', hide)
    for (const [name, fn] of on) window.addEventListener(name, fn, { capture: true, passive: true })
    return () => {
      hide()
      document.removeEventListener('pointerover', move, true)
      document.removeEventListener('focusin', focus)
      document.documentElement.removeEventListener('pointerleave', hide)
      for (const [name, fn] of on) window.removeEventListener(name, fn, { capture: true })
    }
  }, [])
  useLayoutEffect(() => {
    const el = ref.current
    if (!el || !shown) return
    const { box } = shown
    const below = box.bottom + 6 + el.offsetHeight < window.innerHeight - 8
    el.style.left = `${Math.max(8, Math.min(box.left, window.innerWidth - el.offsetWidth - 8))}px`
    el.style.top = `${below ? box.bottom + 6 : Math.max(8, box.top - 6 - el.offsetHeight)}px`
  }, [shown])
  if (!shown) return null
  return <div ref={ref} aria-hidden data-fulltext className="pointer-events-none fixed z-90 w-max max-w-90 animate-fade whitespace-pre-line rounded-md bg-ink px-2.5 py-1.5 text-xs text-inverse [overflow-wrap:anywhere]">{shown.text}</div>
}
