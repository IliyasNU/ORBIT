type Katex = typeof import('katex').default

let katex: Katex | null = null
let loading: Promise<unknown> | null = null

/** The renderer of formulas with its fonts is large and most pages have none, so it comes when the first one is met. */
export const loadKatex = () => (loading ??= Promise.all([import('katex'), import('katex/dist/katex.min.css')]).then(([m]) => { katex = m.default }, () => { loading = null }))
export const hasKatex = () => katex !== null

/** Draws a formula into an element. One that cannot be read is shown as it was written. */
export function drawFormula(el: HTMLElement, tex: string, display: boolean) {
  katex?.render(tex, el, { displayMode: display, throwOnError: false, errorColor: 'var(--ink-3)', maxSize: 20, maxExpand: 200 })
}
