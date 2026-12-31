import type { Browser, BrowserContextOptions, Page } from '@playwright/test'
import { Api, expect, noSidewaysScroll, START, test } from './helpers'

/** The same person on one more device, signed in by hand as there. */
async function device(browser: Browser, email: string, options: BrowserContextOptions = {}) {
  const context = await browser.newContext({ locale: 'ru-RU', timezoneId: 'Asia/Almaty', serviceWorkers: 'block', extraHTTPHeaders: { 'X-Orbit-Now': START }, ...options })
  await context.clock.setFixedTime(new Date(START))
  const page = await context.newPage()
  await page.goto('/')
  await page.getByLabel('Почта').fill(email)
  await page.getByLabel('Пароль').fill('orbit-journey-1')
  await page.getByRole('button', { name: 'Войти' }).click()
  await expect(page).toHaveURL(/\/$/)
  await expect(page.locator('main')).toBeVisible()
  return page
}
const phone = { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true }
/** The connection is there: from now on nothing may be missed. */
const listening = (page: Page) => page.waitForResponse((r) => r.url().endsWith('/api/live') && r.ok())

test('A change on one device appears on the others without a reload', async ({ page, api, at, browser, baseURL }) => {
  await at(START)
  const email = await api.register()
  await api.patch('/api/me/preferences', { onboarded: true })
  await Promise.all([listening(page), page.goto('/tasks')])
  const other = await device(browser, email, { ...phone, baseURL })
  await Promise.all([listening(other), other.goto('/tasks')])

  await test.step('added on the phone, seen on the computer', async () => {
    await other.getByRole('button', { name: 'Добавить', exact: true }).first().click()
    await other.getByRole('dialog').getByRole('textbox').first().fill('Забрать посылку завтра')
    await other.getByRole('dialog').getByRole('button', { name: 'Записать' }).click()
    await expect(page.locator('main').getByText('Забрать посылку', { exact: true })).toBeVisible()
  })
  await test.step('done on the computer, gone from the phone', async () => {
    const [task] = await api.get('/api/tasks')
    await page.getByRole('checkbox', { name: /Забрать посылку/ }).first().click()
    await expect.poll(async () => (await api.get(`/api/tasks/${task.id}`)).status).toBe('done')
    await expect(other.locator('main').getByText('Забрать посылку', { exact: true })).toBeHidden()
  })
  await test.step('the theme and the language belong to the account', async () => {
    await api.patch('/api/me/preferences', { theme: 'dark', locale: 'en' })
    await expect(other.locator('html')).toHaveAttribute('data-theme', 'dark')
    await expect(other.getByRole('link', { name: 'Tasks' })).toBeVisible()
    await expect(page.getByRole('link', { name: 'Tasks' })).toBeVisible()
    await api.patch('/api/me/preferences', { theme: 'light', locale: 'ru' })
    await expect(page.getByRole('link', { name: 'Задачи' })).toBeVisible()
  })
  await test.step('signing the phone out from the computer closes it at once', async () => {
    await page.goto('/settings/profile')
    await page.getByRole('button', { name: 'Завершить' }).click()
    await expect(other).toHaveURL(/\/login/)
  })
  await other.context().close()
})

test('Two devices at rest leave the server alone', async ({ page, api, at, browser, baseURL }) => {
  await at(START)
  const email = await api.register()
  await api.patch('/api/me/preferences', { onboarded: true })
  const other = await device(browser, email, { baseURL })
  await page.goto('/')
  await Promise.all([page, other].map((p) => p.waitForTimeout(4000)))
  const asked: string[] = []
  for (const p of [page, other]) p.on('request', (r) => { if (r.url().includes('/api/')) asked.push(r.url()) })
  await page.waitForTimeout(5000)
  expect(asked).toEqual([])
  await other.context().close()
})

test('Text written on two devices is never lost', async ({ page, api, at, browser, baseURL }) => {
  await at(START)
  const email = await api.register()
  await api.patch('/api/me/preferences', { onboarded: true })
  const { id } = await api.post('/api/pages', { title: 'Конспект' })
  const other = await device(browser, email, { baseURL })
  await Promise.all([listening(page), page.goto(`/p/${id}`)])
  await Promise.all([listening(other), other.goto(`/p/${id}`)])
  const text = (p: Page) => p.locator('.bn-editor')
  await text(page).click()
  await page.keyboard.type('Первая мысль с компьютера')
  await expect(text(other)).toContainText('Первая мысль с компьютера')
  await text(other).getByText('Первая мысль').click()
  await other.keyboard.press('End')
  await other.keyboard.type(' и продолжение с планшета')
  await expect(text(page)).toContainText('и продолжение с планшета')
  await other.context().close()
})

test('An upright tablet has room for the page, and the menu floats above it', async ({ browser, page: first, api, at, baseURL }) => {
  await at(START)
  const email = await api.register()
  await api.semester()
  const page = await device(browser, email, { viewport: { width: 834, height: 1112 }, hasTouch: true, isMobile: true, baseURL })
  const menu = page.getByRole('dialog', { name: 'Меню' })
  await expect(page.getByRole('link', { name: 'План', exact: true })).toBeHidden()
  await page.getByRole('button', { name: 'Показать боковую панель' }).click()
  await menu.getByRole('link', { name: 'План', exact: true }).click()
  await expect(menu).toBeHidden()
  await expect(page).toHaveURL(/\/plan/)
  await expect(page.getByRole('radio', { name: 'Неделя' })).toBeVisible()
  await noSidewaysScroll(page)

  await page.setViewportSize({ width: 744, height: 1133 })
  await page.goto('/plan?view=week')
  await expect(page.locator('[data-item]').nth(6)).toBeVisible()
  await noSidewaysScroll(page)
  await page.context().close()
  await first.close()
})

test('Every month can be reached on a phone', async ({ browser, api, at, baseURL }) => {
  await at(START)
  const email = await api.register()
  await api.patch('/api/me/preferences', { onboarded: true })
  const page = await device(browser, email, { ...phone, baseURL })
  await page.goto('/plan?view=month')
  await expect(page.getByRole('heading', { name: 'Январь 2027' })).toBeVisible()
  await page.getByRole('button', { name: 'Вперёд' }).click()
  await expect(page.getByRole('heading', { name: 'Февраль 2027' })).toBeVisible()
  await page.context().close()
})

test('Without a connection the app opens with what it knew, and catches up afterwards', async ({ browser, api, at, baseURL }) => {
  await at(START)
  const email = await api.register()
  await api.patch('/api/me/preferences', { onboarded: true })
  await api.post('/api/tasks', { title: 'Известная задача' })
  // The clock of the page and the header stay real here: a worker does its own requests.
  const page = await device(browser, email, { ...phone, baseURL, serviceWorkers: 'allow' })
  await page.evaluate(() => navigator.serviceWorker.ready)
  await page.goto('/tasks')
  await expect(page.getByText('Известная задача')).toBeVisible()
  await page.waitForTimeout(6000) // the other screens are fetched while nothing happens
  await page.context().setOffline(true)
  await page.goto('/tasks')
  await expect(page.getByText('Известная задача')).toBeVisible()
  await expect(page.getByText(/Нет сети/)).toBeVisible()
  await api.post('/api/tasks', { title: 'Появилась тем временем' })
  await page.context().setOffline(false)
  await expect(page.getByText('Появилась тем временем')).toBeVisible({ timeout: 15_000 })
  await expect(page.getByText(/Нет сети/)).toBeHidden()
  await page.context().close()
})

test('The browser offers to install ORBIT and explains where to open it', async ({ page, api, at }) => {
  await at(START)
  await api.register()
  await api.patch('/api/me/preferences', { onboarded: true })
  await page.goto('/settings/sync')
  await expect(page.getByText('Работает', { exact: true })).toBeVisible()
  await expect(page.getByText(new URL(page.url()).host)).toBeVisible()
  await page.evaluate(() => window.dispatchEvent(Object.assign(new Event('beforeinstallprompt'), { prompt: async () => { document.title = 'installed'; return { outcome: 'accepted' } } })))
  await page.getByRole('button', { name: 'Установить' }).click()
  await expect(page.getByRole('button', { name: 'Установить' })).toBeHidden()
  const manifest = await (await page.request.get('/manifest.webmanifest')).json()
  expect(manifest).toMatchObject({ display: 'standalone', start_url: '/' })
})
