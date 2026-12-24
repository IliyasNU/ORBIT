export type Parsed = { title: string; price: number | null; currency: string | null; url: string }

const SIGNS: [RegExp, string][] = [[/^(₸|тг\.?|тенге|kzt)$/i, 'KZT'], [/^(₽|руб\.?|рублей|рубля|р\.|rub)$/i, 'RUB'], [/^(\$|usd|долл\.?)$/i, 'USD'], [/^(€|eur|евро)$/i, 'EUR'], [/^(£|gbp)$/i, 'GBP']]
const currencyOf = (sign: string | undefined) => SIGNS.find(([re]) => re.test(sign ?? ''))?.[1] ?? null

const LINK = /(?:https?:\/\/|www\.)\S+|(?<=^|\s)[\w-]+(?:\.[\w-]+)*\.(?:kz|ru|com|org|net|io|shop|store|co|de|uk)(?:\/\S*)?(?=\s|$)/i
const PRICE = /(?:^|\s)([$€£₽₸])?\s?(\d{1,3}(?:[ ,\u00a0\u202f]\d{3})+|\d+)(?:[.,](\d{1,2}))?\s*(k|к|тыс\.?)?\s*(₸|тг\.?|тенге|kzt|₽|руб\.?|рублей|рубля|р\.|rub|\$|usd|долл\.?|€|eur|евро|£|gbp)?$/i
/** In these a two-digit price is ordinary, elsewhere it is rather a part of the name. */
const STRONG = new Set(['USD', 'EUR', 'GBP'])

/** «Лампа 12 990», "Lamp $49 example.com/lamp". A number that may belong to the name, as in «iPhone 17» or «том 2», stays there. */
export function parseWish(text: string, currency: string): Parsed {
  let rest = text.trim().replace(/\s+/g, ' ')
  const link = rest.match(LINK)
  if (link) rest = `${rest.slice(0, link.index)} ${rest.slice(link.index! + link[0].length)}`.trim().replace(/\s+/g, ' ')
  const url = link ? (/^https?:/i.test(link[0]) ? link[0] : `https://${link[0]}`) : ''
  const host = () => { try { return new URL(url).hostname.replace(/^www\./, '') } catch { return url } }
  const none = { title: rest || (link ? host() : ''), price: null, currency: null, url }
  const m = rest.match(PRICE)
  if (!m) return none
  const [, before, , cents, thousands, after] = m
  let whole = m[2]!
  let name = rest.slice(0, m.index)
  const sign = currencyOf(before) ?? currencyOf(after)
  // «iPhone 17 450 000»: the first group belongs to the model, not to the millions.
  if (!sign && /[a-z]$/i.test(name) && /^\d{1,3}(\D\d{3}){2,}$/.test(whole)) { name += ` ${whole.match(/^\d+/)![0]}`; whole = whole.replace(/^\d+\D/, '') }
  const price = Number(`${whole.replace(/\D/g, '')}.${cents ?? 0}`) * (thousands ? 1000 : 1)
  const year = /^20[1-4]\d$/.test(whole) && !cents
  const plain = !sign && !thousands && !/\D/.test(whole) && !cents
  if (!price || (plain && (year || price < (STRONG.has(currency) ? 20 : 100)))) return none
  const title = name.trim().replace(/[\s,;:–—~≈-]+$/u, '').replace(/\s+(?:за|до|около|примерно|в\s+пределах|не\s+дороже|максимум|for|under|up\s+to|about|around|max)$/i, '').replace(/[\s,;:–—-]+$/u, '')
  return { title: title || none.title, price, currency: sign, url }
}
