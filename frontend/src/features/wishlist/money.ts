import { useFormat } from '@/lib/format'

/** ₸, ₽ and other signs that the standard format of a language knows only as a code. */
export function sign(currency: string): string {
  try { return (0).toLocaleString('en', { style: 'currency', currency, currencyDisplay: 'narrowSymbol' }).replace(/[\d.,\s]/g, '') } catch { return currency }
}

export function useMoney() {
  const f = useFormat()
  return (value: number, currency: string) => f.money(Math.round(value * 100) / 100, currency).replace(currency, sign(currency))
}
