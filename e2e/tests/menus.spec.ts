import type { Locator, Page } from '@playwright/test'
import { expect, START, test } from './helpers'

const at9 = (day: string, hour: number) => `${day}T${String(hour).padStart(2, '0')}:00:00+05:00`

// The one before may still be fading out.
const opened = (page: Page) => page.locator('[role=menu][data-state=open]')

/** Opens the menu of the right mouse button and says what is in it. */
async function menuOf(page: Page, target: Locator) {
  await target.click({ button: 'right' })
  await expect(opened(page).getByRole('menuitem', { name: 'Удалить', exact: true })).toBeVisible()
  return opened(page).getByRole('menuitem').allInnerTexts()
}
const pick = (page: Page, name: string) => opened(page).getByRole('menuitem', { name, exact: true }).click()

test('The right mouse button works wherever a task is', async ({ page, api, at }) => {
  await at(START)
  await api.register()
  await api.patch('/api/me/preferences', { onboarded: true })
  const task = (title: string, more: object = {}) => api.post('/api/tasks', { title, estimate_min: 60, ...more })
  const essay = await task('Эссе по истории', { due_date: '2027-01-21' })
  const report = await task('Отчёт по физике', { due_date: '2027-01-20' })
  const book = await task('Дочитать книгу', { due_date: '2027-01-22' })
  await api.post('/api/blocks', { task_id: essay.id, title: '', start_at: at9('2027-01-19', 10), end_at: at9('2027-01-19', 11) })
  await api.post('/api/blocks', { task_id: report.id, title: '', start_at: at9('2027-01-18', 15), end_at: at9('2027-01-18', 16) })
  await api.post('/api/events', { title: 'Встреча с куратором', kind: 'event', start_at: at9('2027-01-20', 12), end_at: at9('2027-01-20', 13) })
  const main = page.locator('main')

  await test.step('in the list of tasks', async () => {
    await page.goto('/tasks')
    expect(await menuOf(page, main.getByText('Дочитать книгу'))).toEqual(expect.arrayContaining(['Готово', 'Перенести', 'Дублировать', 'Удалить']))
    await pick(page, 'Удалить')
    await expect(main.getByText('Дочитать книгу')).toBeHidden()
    await page.getByRole('button', { name: 'Отменить' }).click()
    await expect(main.getByText('Дочитать книгу')).toBeVisible()
  })

  await test.step('a block in the week: its time and its task', async () => {
    await page.goto('/plan')
    const block = page.locator('[data-item]', { hasText: 'Эссе по истории' })
    const items = await menuOf(page, block)
    expect(items).toEqual(expect.arrayContaining(['Открыть задачу', 'Начать фокус', 'Пропустить', 'Разрешить двигать', 'Убрать из плана', 'Приоритет', 'Дублировать', 'Удалить']))
    expect(items.filter((x) => x === 'Начать фокус')).toHaveLength(1)
    await pick(page, 'Убрать из плана')
    await expect(block).toBeHidden()
    await page.getByRole('button', { name: 'Отменить' }).click()
    await expect(block).toBeVisible()
    await menuOf(page, block)
    await pick(page, 'Удалить')
    await expect(block).toBeHidden()
    await expect.poll(async () => (await api.get('/api/tasks')).map((x: { title: string }) => x.title).sort()).toEqual(['Дочитать книгу', 'Отчёт по физике'])
  })

  await test.step('a due date above the week, an event, and the free time', async () => {
    expect(await menuOf(page, main.getByTitle('Срок: Дочитать книгу'))).toContain('Удалить')
    await page.keyboard.press('Escape')
    const event = page.locator('[data-item]', { hasText: 'Встреча с куратором' })
    expect(await menuOf(page, event)).toEqual(['Открыть', 'Изменить событие', 'Удалить'])
    await pick(page, 'Изменить событие')
    await expect(page.getByRole('dialog').getByRole('textbox', { name: 'Название' })).toHaveValue('Встреча с куратором')
    await page.keyboard.press('Escape')
    const box = (await event.boundingBox())!
    await page.mouse.click(box.x + box.width / 2, box.y + box.height * 2.17, { button: 'right' })
    await pick(page, 'Новое событие')
    await expect(page.getByRole('dialog')).toContainText('20 янв')
    await expect(page.getByRole('dialog').getByRole('textbox', { name: 'Начало' })).toHaveValue('14:00')
    await page.keyboard.press('Escape')
    await expect(page.getByRole('dialog')).toBeHidden()
    await menuOf(page, event)
    await pick(page, 'Удалить')
    await expect(event).toBeHidden()
  })

  await test.step('in the month', async () => {
    await page.goto('/plan?view=month')
    await menuOf(page, main.getByRole('button', { name: 'Дочитать книгу', exact: true }))
    await pick(page, 'Удалить')
    await expect(main.getByRole('button', { name: 'Дочитать книгу', exact: true })).toBeHidden()
  })

  await test.step('in the schedule of today', async () => {
    await page.goto('/')
    const row = page.locator('[data-item].group\\/row', { hasText: 'Отчёт по физике' })
    expect(await menuOf(page, row)).toEqual(expect.arrayContaining(['Открыть задачу', 'Убрать из плана', 'Удалить']))
    await pick(page, 'Открыть задачу')
    await expect(page).toHaveURL(new RegExp(`task=${report.id}`))
    await menuOf(page, row)
    await pick(page, 'Удалить')
    await expect(row).toBeHidden()
    await expect.poll(async () => (await api.get('/api/tasks')).length).toBe(0)
  })
})
