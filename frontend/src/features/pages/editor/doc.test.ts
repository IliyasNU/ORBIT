import { describe, expect, it } from 'vitest'
import { asAddress, fit, textOf, tidy, otherLayout, taskOf } from './doc'

const p = (text: string, extra = {}) => ({ id: text, type: 'paragraph', props: {}, content: text ? [{ type: 'text', text, styles: {} }] : [], children: [], ...extra })

describe('documents', () => {
  it('reads text from any content', () => {
    expect(textOf([{ type: 'text', text: 'Раз ' }, { type: 'link', href: '/', content: [{ type: 'text', text: 'два' }] }])).toBe('Раз два')
    expect(textOf({ type: 'tableContent', rows: [{ cells: [{ type: 'tableCell', content: [{ type: 'text', text: 'а' }] }, 'б'] }] })).toBe('а б')
    expect(textOf(undefined)).toBe('')
  })
  it('turns unknown blocks and parts into text instead of failing', () => {
    const doc = fit([{ id: '1', type: 'mermaid', props: { title: 'Схема' }, children: [p('внутри')] }, p('', { content: [{ type: 'mention', content: 'Аня' }] }), null as never])
    expect(doc).toMatchObject([{ type: 'paragraph', content: 'Схема', children: [{ type: 'paragraph' }] }, { content: [{ type: 'text', text: 'Аня' }] }])
  })
  it('keeps known blocks as they are', () => {
    const table = { id: 't', type: 'table', props: { textColor: 'default' }, content: { type: 'tableContent', rows: [] }, children: [] }
    expect(fit([table])).toEqual([table])
  })
  it('stores an empty page as an empty list', () => {
    expect(tidy([p('')])).toEqual([])
    expect(tidy([p(''), p('')])).toEqual([])
    expect(tidy([p(''), p('а')])).toHaveLength(2)
    expect(tidy([p('', { children: [p('а')] })])).toHaveLength(1)
  })
})

describe('asAddress', () => {
  it('accepts links, mail and bare domains', () => {
    expect(asAddress('https://a.kz/x?y')).toBe('https://a.kz/x?y')
    expect(asAddress('example.kz/courses')).toBe('https://example.kz/courses')
    expect(asAddress('ivan@example.kz')).toBe('mailto:ivan@example.kz')
    expect(asAddress('/p/123')).toBe('/p/123')
  })
  it('leaves words to the search', () => {
    for (const text of ['', 'Физика', 'лекция 3', 'javascript:alert(1)', 'v2.0']) expect(asAddress(text)).toBeNull()
  })
})

describe('otherLayout', () => {
  it('reads words typed in the wrong layout', () => {
    expect(otherLayout('cgbcjr')).toBe('список')
    expect(otherLayout('ефиду')).toBe('table')
  })
})

describe('taskOf', () => {
  const id = '1347c07b-30f3-47e8-90dc-df670f134bd1'
  it('finds the task behind a line', () => {
    expect(taskOf([{ type: 'text', text: 'к среде: ' }, { type: 'link', href: `/tasks/${id}`, content: [] }])).toBe(id)
    expect(taskOf([{ type: 'link', href: `/p/${id}`, content: [] }])).toBeNull()
    expect(taskOf('plain')).toBeNull()
  })
})
