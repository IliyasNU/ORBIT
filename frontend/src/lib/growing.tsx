import { type ReactNode, useCallback, useEffect, useRef, useState } from 'react'

/** The scrolling box an element lives in; the window when there is none. */
const scrollerOf = (el: HTMLElement): HTMLElement | null => {
  for (let x = el.parentElement; x; x = x.parentElement) if (/auto|scroll/.test(getComputedStyle(x).overflowY)) return x
  return null
}

/**
 * A long list begins with as much as fits on a few screens and grows while one scrolls, so that hundreds of rows open as
 * fast as ten. `more` goes below the last row. `reveal` makes sure that a certain row is there.
 */
export function useGrowing(total: number, first = 60, step = 120): { limit: number; more: ReactNode; reveal: (index: number) => void } {
  const [limit, setLimit] = useState(first)
  const mark = useRef<HTMLDivElement>(null)
  const open = limit < total
  // Observed anew after every step: a mark that is still in sight would not be reported a second time.
  useEffect(() => {
    if (!open || !mark.current) return
    const watch = new IntersectionObserver(([e]) => e!.isIntersecting && setLimit((x) => x + step), { root: scrollerOf(mark.current), rootMargin: '1200px' })
    watch.observe(mark.current)
    return () => watch.disconnect()
  }, [open, limit, step])
  const reveal = useCallback((index: number) => setLimit((x) => Math.max(x, index + 20)), [])
  return { limit, more: open && <div ref={mark} aria-hidden className="h-px" />, reveal }
}
