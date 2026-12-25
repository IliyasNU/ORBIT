import { Fragment, type ReactNode } from 'react'
import { Link } from 'react-router'
import { Formula } from './Formula'

/** What closes a formula that has its lines to itself, `$$…$$` or `\[…\]`. With words after it, it belongs to the sentence. */
function displayEnd(line: string): string | null {
  const m = line.trim().match(/^(\$\$|\\\[)(.*)$/)
  if (!m) return null
  const close = m[1] === '$$' ? '$$' : '\\]'
  const at = m[2]!.indexOf(close)
  return at < 0 || at === m[2]!.length - 2 ? close : null
}

/** A small, safe Markdown renderer for assistant answers: no raw HTML, only web and in-app links. */
export function Markdown({ text }: { text: string }) {
  const blocks: ReactNode[] = []
  const lines = text.replace(/\r/g, '').split('\n')
  let i = 0
  const item = /^(\s*)([-*•]|\d+[.)])\s+(.*)$/
  while (i < lines.length) {
    const line = lines[i]!
    if (!line.trim()) { i++; continue }
    if (line.startsWith('```')) {
      const code: string[] = []
      for (i++; i < lines.length && !lines[i]!.startsWith('```'); i++) code.push(lines[i]!)
      i++
      blocks.push(<pre key={i} className="scroll-area my-2 rounded-lg bg-sunken p-3 font-mono text-xs leading-5">{code.join('\n')}</pre>)
      continue
    }
    const close = displayEnd(line)
    if (close) {
      const body = [line.trim().slice(2)]
      while (!body.at(-1)!.trimEnd().endsWith(close) && i + 1 < lines.length) body.push(lines[++i]!)
      i++
      const tex = body.join('\n').trimEnd()
      blocks.push(<Formula key={i} display tex={tex.endsWith(close) ? tex.slice(0, -2).trim() : tex} />)
      continue
    }
    const head = line.match(/^#{1,4}\s+(.*)$/)
    if (head) { blocks.push(<p key={i} className="mb-1 mt-3 font-semibold first:mt-0">{inline(head[1]!)}</p>); i++; continue }
    if (item.test(line)) {
      const rows: { depth: number; mark: string; body: string }[] = []
      for (; i < lines.length; i++) {
        const m = lines[i]!.match(item)
        if (m) rows.push({ depth: Math.min(2, Math.floor(m[1]!.length / 2)), mark: /\d/.test(m[2]!) ? m[2]!.replace(')', '.') : '', body: m[3]! })
        else if (lines[i]!.trim() && /^\s/.test(lines[i]!) && rows.length) rows.at(-1)!.body += ` ${lines[i]!.trim()}`
        else break
      }
      blocks.push(
        <ul key={i} className="my-1.5 flex flex-col gap-1">
          {rows.map((r, k) => (
            // biome-ignore lint: list items are positional
            <li key={k} className="flex gap-2" style={{ paddingLeft: r.depth * 16 }}><span className="w-3 shrink-0 text-ink-3 tabular-nums">{r.mark || '–'}</span><span className="min-w-0">{inline(r.body)}</span></li>
          ))}
        </ul>,
      )
      continue
    }
    const para: string[] = []
    while (i < lines.length && lines[i]!.trim() && !item.test(lines[i]!) && !/^(#{1,4}\s|```)/.test(lines[i]!) && !displayEnd(lines[i]!)) para.push(lines[i++]!)
    blocks.push(<p key={i} className="my-1.5 first:mt-0 last:mb-0">{para.map((l, k) => <Fragment key={k}>{k > 0 && <br />}{inline(l)}</Fragment>)}</p>)
  }
  return <div className="[overflow-wrap:anywhere]">{blocks}</div>
}

// Formulas come first: a star or an underscore inside of them is not emphasis. «$5 and $10» and «50$, 100$» are not.
const TOKEN = /(\$\$[^$]+\$\$|(?<![0-9A-Za-z])\$(?=[^\s$])[^$\n]*(?<=[^\s$])\$(?!\d)|\\\(.+?\\\)|\\\[.+?\\\]|\*\*[^*]+\*\*|__[^_]+__|`[^`]+`|\[[^\]]+\]\([^)\s]+\)|\*[^*\s][^*]*\*)/g

function inline(text: string): ReactNode[] {
  return text.split(TOKEN).map((part, i) => {
    const tex = part.match(/^\$\$?(.+?)\$?\$$/s)?.[1] ?? part.match(/^\\[([](.+)\\[)\]]$/)?.[1]
    if (tex) return <Formula key={i} tex={tex.trim()} />
    if (/^(\*\*|__).+\1$/.test(part)) return <strong key={i} className="font-semibold">{inline(part.slice(2, -2))}</strong>
    if (/^`.+`$/.test(part)) return <code key={i} className="rounded-sm bg-hover px-1 py-px font-mono text-[0.92em]">{part.slice(1, -1)}</code>
    const link = part.match(/^\[([^\]]+)\]\(([^)\s]+)\)$/)
    if (link) {
      const [, label, href] = link as unknown as [string, string, string]
      if (/^\/(?!\/)/.test(href)) return <Link key={i} to={href} className="underline decoration-line-strong underline-offset-2 hover:decoration-ink">{label}</Link>
      if (/^https?:\/\//.test(href)) return <a key={i} href={href} target="_blank" rel="noreferrer noopener" className="underline decoration-line-strong underline-offset-2 hover:decoration-ink">{label}</a>
      return label
    }
    if (/^\*[^*]+\*$/.test(part)) return <em key={i}>{part.slice(1, -1)}</em>
    return part
  })
}
