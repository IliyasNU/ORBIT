import { useCallback, useEffect, useRef, useState } from 'react'

/** Local text that saves itself shortly after typing stops, on blur and when the component goes away. */
export function useAutosave(value: string, save: (v: string) => void, delay = 700) {
  const [draft, setDraft] = useState(value)
  const dirty = useRef(false)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  const latest = useRef({ draft, save })
  latest.current = { draft, save }

  useEffect(() => { if (!dirty.current) setDraft(value) }, [value])
  const flush = useCallback(() => {
    clearTimeout(timer.current)
    if (!dirty.current) return
    dirty.current = false
    latest.current.save(latest.current.draft)
  }, [])
  useEffect(() => flush, [flush])
  return {
    draft,
    flush,
    set: (v: string) => {
      dirty.current = true
      setDraft(v)
      latest.current.draft = v
      clearTimeout(timer.current)
      timer.current = setTimeout(flush, delay)
    },
  }
}
