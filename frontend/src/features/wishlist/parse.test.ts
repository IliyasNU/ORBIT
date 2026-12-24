import { describe, expect, it } from 'vitest'
import { parseWish } from './parse'

const read = (text: string, currency = 'KZT') => { const { title, price, currency: c, url } = parseWish(text, currency); return [title, price, c, url] }

describe('a wish written in one line', () => {
  it('takes the price from the end', () => {
    expect(read('Лампа 12 990')).toEqual(['Лампа', 12990, null, ''])
    expect(read('Лампа 12990 ₸')).toEqual(['Лампа', 12990, 'KZT', ''])
    expect(read('Кроссовки за 35к')).toEqual(['Кроссовки', 35000, null, ''])
    expect(read('Наушники до 40к')).toEqual(['Наушники', 40000, null, ''])
    expect(read('Рюкзак не дороже 25 000 тг')).toEqual(['Рюкзак', 25000, 'KZT', ''])
    expect(read('Чай — 1 250,50 тг')).toEqual(['Чай', 1250.5, 'KZT', ''])
    expect(read('Lamp $49', 'KZT')).toEqual(['Lamp', 49, 'USD', ''])
    expect(read('Laptop 1,299', 'EUR')).toEqual(['Laptop', 1299, null, ''])
    expect(read('Машина 17 450 000')).toEqual(['Машина', 17450000, null, ''])
    expect(read('Lamp 49', 'EUR')).toEqual(['Lamp', 49, null, ''])
  })
  it('leaves numbers that belong to the name', () => {
    for (const x of ['iPhone 17', 'Курс общей физики, том 2', 'Календарь 2027', 'Лампа']) expect(read(x)).toEqual([x, null, null, ''])
    expect(read('Календарь 2027 3500')).toEqual(['Календарь 2027', 3500, null, ''])
    expect(read('iPhone 17 450 000')).toEqual(['iPhone 17', 450000, null, ''])
  })
  it('keeps the link apart', () => {
    expect(read('Наушники 149 990 https://kaspi.kz/shop/p/1')).toEqual(['Наушники', 149990, null, 'https://kaspi.kz/shop/p/1'])
    expect(read('flip.kz/catalog?prod=1 Кормен 9 500')).toEqual(['Кормен', 9500, null, 'https://flip.kz/catalog?prod=1'])
    expect(read('https://www.flip.kz/catalog?prod=1')).toEqual(['flip.kz', null, null, 'https://www.flip.kz/catalog?prod=1'])
  })
})
