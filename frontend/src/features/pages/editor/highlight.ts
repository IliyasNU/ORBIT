/**
 * Quiet colours for code through the browser's own highlight registry: the document itself is not touched, so typing
 * stays fast and nothing extra is saved. Browsers without it show plain code.
 */
const WORDS: Record<string, string> = {
  c: 'auto break case char const continue default do double else enum extern float for goto if inline int long register return short signed sizeof static struct switch typedef union unsigned void volatile while class public private protected virtual template typename namespace using new delete this throw try catch bool true false nullptr constexpr override final',
  js: 'async await break case catch class const continue debugger default delete do else enum export extends false finally for from function if implements import in instanceof interface let new null of private protected public return static super switch this throw true try type typeof undefined var void while yield',
  py: 'and as assert async await break class continue def del elif else except False finally for from global if import in is lambda match None nonlocal not or pass raise return self True try while with yield',
  go: 'break case chan const continue default defer else error fallthrough false for func go goto if import int interface map nil package range return select string struct switch true type var bool byte float64 make new append len',
  java: 'abstract boolean break byte case catch char class const continue default do double else enum extends false final finally float for if implements import instanceof int interface long new null package private protected public return short static super switch this throw throws true try void volatile while var record override fun val when object data',
  sql: 'select from where and or not null insert into values update set delete create table alter drop index primary key foreign references join left right inner outer on group by order having limit offset as distinct union all case when then else end count sum avg min max begin commit',
  sh: 'if then else elif fi for in do done while case esac function return export local echo cd exit set',
  rust: 'as async await break const continue crate dyn else enum extern false fn for if impl in let loop match mod move mut pub ref return self static struct super trait true type unsafe use where while',
}
const FAMILY: Record<string, string> = { cpp: 'c', c: 'c', csharp: 'java', javascript: 'js', typescript: 'js', json: 'js', python: 'py', go: 'go', java: 'java', kotlin: 'java', sql: 'sql', bash: 'sh', rust: 'rust', html: 'js', css: 'js' }
const HASH = new Set(['py', 'sh'])
const KINDS = ['comment', 'string', 'keyword', 'number'] as const

type Token = { from: number; to: number; kind: (typeof KINDS)[number] }

export function tokenize(code: string, language: string): Token[] {
  const family = FAMILY[language]
  if (!family) return []
  const words = new Set(WORDS[family]!.split(' '))
  const comment = HASH.has(family) ? '#[^\\n]*' : family === 'sql' ? '--[^\\n]*|/\\*[\\s\\S]*?\\*/' : language === 'html' ? '<!--[\\s\\S]*?-->' : '//[^\\n]*|/\\*[\\s\\S]*?\\*/'
  const strings = `${family === 'py' ? '"""[\\s\\S]*?"""|\'\'\'[\\s\\S]*?\'\'\'|' : ''}"(?:\\\\.|[^"\\\\\\n])*"|'(?:\\\\.|[^'\\\\\\n])*'|\`(?:\\\\.|[^\`\\\\])*\``
  const all = new RegExp(`(${comment})|(${strings})|(\\b\\d[\\w.]*\\b)|([A-Za-z_][\\w]*)`, 'g')
  const out: Token[] = []
  for (const m of code.matchAll(all)) {
    const kind = m[1] !== undefined ? 'comment' : m[2] !== undefined ? 'string' : m[3] !== undefined ? 'number' : words.has(family === 'sql' ? m[0].toLowerCase() : m[0]) ? 'keyword' : null
    if (kind) out.push({ from: m.index, to: m.index + m[0].length, kind })
  }
  return out
}

let frame = 0
/** Repaints every code block on the screen, at most once per frame. */
export function paintCode() {
  if (typeof CSS === 'undefined' || !('highlights' in CSS)) return
  cancelAnimationFrame(frame)
  frame = requestAnimationFrame(() => {
    const ranges: Record<string, Range[]> = Object.fromEntries(KINDS.map((k) => [k, []]))
    for (const block of document.querySelectorAll<HTMLElement>('.page-editor [data-content-type=codeBlock]')) {
      const code = block.querySelector('code')
      if (!code) continue
      const nodes: [Text, number][] = []
      const walker = document.createTreeWalker(code, NodeFilter.SHOW_TEXT)
      let length = 0
      while (walker.nextNode()) { const n = walker.currentNode as Text; nodes.push([n, length]); length += n.length }
      const point = (at: number, end: boolean): [Text, number] | null => {
        const hit = nodes.findLast(([, start]) => (end ? start < at : start <= at))
        return hit ? [hit[0], at - hit[1]] : null
      }
      for (const token of tokenize(code.textContent ?? '', block.dataset.language ?? 'text')) {
        const [a, b] = [point(token.from, false), point(token.to, true)]
        if (!a || !b) continue
        const range = new Range()
        range.setStart(...a)
        range.setEnd(...b)
        ranges[token.kind]!.push(range)
      }
    }
    for (const kind of KINDS) CSS.highlights.set(`code-${kind}`, new Highlight(...ranges[kind]!))
  })
}
