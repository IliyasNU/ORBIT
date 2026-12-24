import { describe, expect, it } from 'vitest'
import { family, type PageNode } from '@/api/pages'
import { ancestorsOf, dropAt, flatten, placed } from './tree'

const node = (id: string, parent_id: string | null = null, extra: Partial<PageNode> = {}) =>
  ({ id, parent_id, kind: 'page', title: id, icon: '', position: 0, favorite: false, is_template: false, course_id: null, project_id: null, has_children: false, updated_at: '', ...extra }) as PageNode
// a ─ a1 ─ a11, a2 · b · db (database)
const nodes = [node('a'), node('a1', 'a'), node('a11', 'a1'), node('a2', 'a'), node('b'), node('db', null, { kind: 'database' }), node('t', null, { is_template: true })]
const all = new Set(['a', 'a1'])
const ids = (list: { node: PageNode }[]) => list.map((l) => l.node.id)

describe('page tree', () => {
  it('shows only opened branches and leaves templates out', () => {
    expect(ids(flatten(nodes, new Set()))).toEqual(['a', 'b', 'db'])
    expect(ids(flatten(nodes, all))).toEqual(['a', 'a1', 'a11', 'a2', 'b', 'db'])
    expect(flatten(nodes, all).map((l) => l.depth)).toEqual([0, 1, 2, 1, 0, 0])
  })
  it('puts pages with an unknown parent on the top level', () => {
    expect(ids(flatten([node('x', 'gone')], new Set()))).toEqual(['x'])
  })
  it('knows ancestors and families', () => {
    expect(ancestorsOf(nodes, 'a11')).toEqual(['a1', 'a'])
    expect([...family(nodes, 'a')].sort()).toEqual(['a', 'a1', 'a11', 'a2'])
  })
  it('drops before, inside and after', () => {
    const lines = flatten(nodes, new Set())
    expect(dropAt(lines, nodes, 'b', 'a', 0.1, 0)?.place).toEqual({ parent_id: null, before: 'a' })
    expect(dropAt(lines, nodes, 'b', 'a', 0.5, 0)?.place).toEqual({ parent_id: 'a' })
    expect(dropAt(lines, nodes, 'b', 'a', 0.9, 0)?.place).toEqual({ parent_id: null, after: 'a' })
  })
  it('puts a page first into an open branch and out of a branch by moving left', () => {
    const lines = flatten(nodes, all)
    expect(dropAt(lines, nodes, 'b', 'a', 0.9, 0)?.place).toEqual({ parent_id: 'a', before: 'a1' })
    expect(dropAt(lines, nodes, 'b', 'a2', 0.9, 1)?.place).toEqual({ parent_id: 'a', after: 'a2' })
    expect(dropAt(lines, nodes, 'b', 'a2', 0.9, 0)).toEqual({ place: { parent_id: null, after: 'a' }, mark: { id: 'a2', edge: 'bottom', depth: 0 } })
  })
  it('refuses a page inside itself and a database inside a database', () => {
    const lines = flatten(nodes, all)
    expect(dropAt(lines, nodes, 'a', 'a11', 0.5, 0)).toBeNull()
    expect(dropAt([...lines, { node: node('d2', null, { kind: 'database' }), depth: 0, open: false, parent: false, last: true }], [...nodes, node('d2', null, { kind: 'database' })], 'd2', 'db', 0.5, 0)).toBeNull()
  })
  it('moves at once', () => {
    const next = placed(nodes, 'b', { parent_id: 'a', before: 'a2' })
    expect(ids(flatten(next, all))).toEqual(['a', 'a1', 'a11', 'b', 'a2', 'db'])
    expect(placed(nodes, 'a', { parent_id: 'db' }).map((n) => n.id)).toEqual(['b', 'db', 't'])
  })
})
