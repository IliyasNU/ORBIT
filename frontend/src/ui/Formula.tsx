import { useEffect, useRef, useState } from 'react'
import { drawFormula, hasKatex, loadKatex } from '@/lib/katex'

/** Mathematics in running text. Its source stands there until the renderer has arrived. */
export function Formula({ tex, display = false }: { tex: string; display?: boolean }) {
  const ref = useRef<HTMLSpanElement>(null)
  const [ready, setReady] = useState(hasKatex)
  useEffect(() => { if (!ready) void loadKatex().then(() => setReady(hasKatex())) }, [ready])
  useEffect(() => { if (ready && ref.current) drawFormula(ref.current, tex, display) }, [ready, tex, display])
  const className = display ? 'my-2 block overflow-x-auto overflow-y-hidden text-center [&_.katex-display]:m-0' : undefined
  return ready ? <span ref={ref} className={className} /> : <span className={className}>{tex}</span>
}
