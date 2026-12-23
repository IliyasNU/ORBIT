/** Russian needs three forms: 1 задача, 2 задачи, 5 задач. */
export function ru(n: number, one: string, few: string, many: string): string {
  const a = Math.abs(n) % 100
  const b = a % 10
  const word = !Number.isInteger(n) ? few : a > 10 && a < 20 ? many : b === 1 ? one : b >= 2 && b <= 4 ? few : many
  return `${n.toLocaleString('ru-RU')} ${word}`
}

export function en(n: number, one: string, many = `${one}s`): string {
  return `${n.toLocaleString('en-US')} ${n === 1 ? one : many}`
}
