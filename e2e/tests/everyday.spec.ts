import { devices } from '@playwright/test'
import { expect, noSidewaysScroll, test } from './helpers'

test('the assistant proposes, the user decides, everything can be undone', async ({ page, api, at }) => {
  await at(api.now)
  await api.register()
  await api.patch('/api/me/preferences', { onboarded: true })
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Расписание' })).toBeVisible()
  await page.keyboard.press('Control+j')
  const ask = page.getByRole('textbox', { name: /Спросите/ })
  await ask.fill('Добавь задачу: написать тесты к API завтра 2ч')
  await ask.press('Enter')
  const count = async () => { const r = await api.get('/api/tasks?status=open'); return (r.items ?? r).length }
  await expect(page.getByRole('button', { name: 'Принять' })).toBeVisible()
  expect(await count()).toBe(0)
  await page.getByRole('button', { name: 'Принять' }).click()
  await expect(page.getByText('Сделано')).toBeVisible()
  expect(await count()).toBe(1)
  await page.getByRole('button', { name: 'Отменить' }).click()
  await expect(page.getByText('Отменено')).toBeVisible()
  expect(await count()).toBe(0)
})

test('everything can be downloaded, cleared and restored', async ({ page, api, at }) => {
  await at(api.now)
  await api.register()
  await api.semester()
  const before = await api.get('/api/courses')
  await page.goto('/settings/data')
  const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Скачать архив' }).or(page.getByRole('link', { name: 'Скачать архив' })).click()])
  const archive = await download.path()
  await page.getByRole('button', { name: 'Очистить пространство' }).click()
  await page.getByRole('alertdialog').or(page.getByRole('dialog')).getByRole('button', { name: 'Очистить пространство' }).click()
  await expect.poll(async () => (await api.get('/api/courses')).length).toBe(0)
  await page.locator('input[type=file]').first().setInputFiles({ name: 'orbit.zip', mimeType: 'application/zip', buffer: (await import('node:fs')).readFileSync(archive) })
  await page.getByRole('button', { name: /Заменить всё|Добавить к текущему/ }).first().click()
  await expect(page.getByText('Архив восстановлен')).toBeVisible({ timeout: 20_000 })
  expect((await api.get('/api/courses')).map((c: any) => c.title).sort()).toEqual(before.map((c: any) => c.title).sort())
})

test.describe('on a phone, in English', () => {
  const { defaultBrowserType: _, ...phone } = devices['iPhone 13']
  test.use({ ...phone, locale: 'en-GB' })

  test('every screen fits and the day can be run with a thumb', async ({ page, api, at }) => {
    test.setTimeout(90_000)
    await at('2027-01-19T08:30:00+05:00')
    await api.register('Dana', 'en')
    await api.semester()
    const [course] = await api.get('/api/courses')
    const projects = await api.get('/api/projects')
    const roadmap = projects.find((p: any) => p.kind === 'roadmap')
    const project = projects.find((p: any) => p.kind === 'project')
    for (const path of ['/', '/plan', '/plan?view=month', '/plan?view=term', '/tasks', '/courses', `/courses/${course.id}`, '/projects', `/projects/${project.id}`, '/roadmaps', `/roadmaps/${roadmap.id}`, '/goals', '/insights', '/review', '/wishlist', '/pages', '/import', '/settings', '/settings/planning', '/settings/data']) {
      await page.goto(path)
      await expect(page.locator('#content, main').first()).toBeVisible()
      await noSidewaysScroll(page)
    }
    await page.goto('/')
    await page.getByRole('button', { name: 'Add', exact: true }).click()
    await page.getByRole('textbox', { name: 'New task' }).fill('Call the dean tomorrow at 10:00 15 min')
    await page.getByRole('button', { name: /^Add|^Capture|^Save/ }).last().click()
    await expect.poll(async () => { const r = await api.get('/api/tasks?status=open&limit=500'); return (r.items ?? r).find((t: any) => t.title === 'Call the dean')?.due_time?.slice(0, 5) }).toBe('10:00')
    await page.getByRole('navigation').getByText('Menu').click()
    await page.getByRole('link', { name: 'Insights' }).click()
    await expect(page).toHaveURL(/insights/)
  })
})
