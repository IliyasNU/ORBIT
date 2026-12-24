import { family, type PageNode, type Place } from '@/api/pages'

export type Line = { node: PageNode; depth: number; open: boolean; parent: boolean; last: boolean }

/** Visible lines of the tree in display order. Templates live on their own screen. */
export function flatten(nodes: PageNode[], open: Set<string>): Line[] {
  const known = new Set(nodes.map((n) => n.id))
  const below = new Map<string | null, PageNode[]>()
  for (const n of nodes) {
    if (n.is_template) continue
    const key = n.parent_id && known.has(n.parent_id) ? n.parent_id : null
    below.set(key, [...(below.get(key) ?? []), n])
  }
  const lines: Line[] = []
  const walk = (id: string | null, depth: number) => {
    const list = below.get(id) ?? []
    list.forEach((node, i) => {
      const parent = below.has(node.id)
      const shown = parent && open.has(node.id)
      lines.push({ node, depth, open: shown, parent, last: i === list.length - 1 })
      if (shown) walk(node.id, depth + 1)
    })
  }
  walk(null, 0)
  return lines
}

export function ancestorsOf(nodes: PageNode[], id: string): string[] {
  const by = new Map(nodes.map((n) => [n.id, n]))
  const out: string[] = []
  for (let at = by.get(id)?.parent_id; at && !out.includes(at); at = by.get(at)?.parent_id) out.push(at)
  return out
}

/** Where a dragged page would land and where to draw the mark. */
export type Drop = { place: Place; mark: { id: string; edge: 'top' | 'bottom' | 'inside'; depth: number } }

/**
 * `ratio` is the height inside the line under the pointer (0 top, 1 bottom), `level` the depth the pointer is at.
 * Under the last page of a branch, moving to the left takes the page out of the branch.
 */
export function dropAt(lines: Line[], nodes: PageNode[], dragged: string, over: string, ratio: number, level: number): Drop | null {
  const index = lines.findIndex((l) => l.node.id === over)
  const line = lines[index]
  const moving = nodes.find((n) => n.id === dragged)
  if (!line || !moving || family(nodes, dragged).has(over)) return null
  const { node, depth } = line
  if (ratio < 0.28) return { place: { parent_id: node.parent_id, before: node.id }, mark: { id: node.id, edge: 'top', depth } }
  if (ratio <= 0.72) {
    if (node.kind === 'database' && moving.kind === 'database') return null
    return { place: { parent_id: node.id }, mark: { id: node.id, edge: 'inside', depth } }
  }
  const next = lines[index + 1]
  if (line.open && next) return { place: { parent_id: node.id, before: next.node.id }, mark: { id: node.id, edge: 'bottom', depth: depth + 1 } }
  let at = line
  while (at.last && at.depth > level) {
    const up = lines.find((l) => l.node.id === at.node.parent_id)
    if (!up) break
    at = up
  }
  if (at.node.id === dragged) return null
  return { place: { parent_id: at.node.parent_id, after: at.node.id }, mark: { id: node.id, edge: 'bottom', depth: at.depth } }
}

/** The tree as it looks right after the move, before the server confirms it. */
export function placed(nodes: PageNode[], id: string, place: Place): PageNode[] {
  const page = nodes.find((n) => n.id === id)
  if (!page) return nodes
  if (nodes.find((n) => n.id === place.parent_id)?.kind === 'database') {
    const gone = family(nodes, id)
    return nodes.filter((n) => !gone.has(n.id))
  }
  const rest = nodes.filter((n) => n.id !== id)
  const moved = { ...page, parent_id: place.parent_id }
  const anchor = rest.findIndex((n) => n.id === (place.before ?? place.after))
  const index = anchor < 0 ? rest.length : place.before ? anchor : anchor + 1
  const next = [...rest.slice(0, index), moved, ...rest.slice(index)]
  return next.map((n) => ({ ...n, has_children: next.some((x) => x.parent_id === n.id) }))
}
