import { createHmac } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { expect, START, test } from './helpers'

const later = (minutes: number) => new Date(Date.parse(START) + minutes * 60_000).toISOString()

/** What an authenticator app shows at this moment (RFC 6238). */
function totp(secret: string, iso: string) {
  const bits = [...secret].map((c) => 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'.indexOf(c).toString(2).padStart(5, '0')).join('')
  const step = Buffer.alloc(8)
  step.writeBigUInt64BE(BigInt(Math.floor(Date.parse(iso) / 30_000)))
  const digest = createHmac('sha1', Buffer.from(bits.match(/.{8}/g)!.map((b) => Number.parseInt(b, 2)))).update(step).digest()
  return String((digest.readUInt32BE(digest[19]! & 15) & 0x7fffffff) % 1_000_000).padStart(6, '0')
}

test('Signing out, and a second step of signing in', async ({ page, api, at }) => {
  await at(START)
  const email = await api.register()
  await api.patch('/api/me/preferences', { onboarded: true })
  const signIn = async () => {
    await page.getByLabel('Почта').fill(email)
    await page.getByRole('textbox', { name: 'Пароль' }).fill('orbit-journey-1')
    await page.getByRole('button', { name: 'Войти' }).click()
  }

  await test.step('out from the settings and from the menu next to the name', async () => {
    await page.goto('/settings')
    await page.getByRole('navigation', { name: 'Настройки' }).getByRole('button', { name: 'Выйти' }).click()
    await expect(page).toHaveURL(/\/login/)
    await page.goto('/')
    await expect(page).toHaveURL(/\/login/)
    await signIn()
    await page.getByRole('button', { name: 'Данияр' }).click()
    await page.getByRole('menuitem', { name: 'Выйти' }).click()
    await expect(page).toHaveURL(/\/login/)
    await signIn()
    await expect(page.getByRole('link', { name: 'Задачи' })).toBeVisible()
  })

  let secret = ''
  let codes: string[] = []
  await test.step('switched on with the app, and the recovery codes are saved', async () => {
    await page.goto('/settings/profile')
    await page.getByRole('button', { name: 'Включить', exact: true }).click()
    const dialog = page.getByRole('dialog')
    await dialog.getByLabel('Пароль').fill('not this one')
    await dialog.getByRole('button', { name: 'Дальше' }).click()
    await expect(dialog.getByRole('alert')).toHaveText('Неверный пароль')
    await dialog.getByLabel('Пароль').fill('orbit-journey-1')
    await dialog.getByRole('button', { name: 'Дальше' }).click()
    await expect(dialog.getByRole('img', { name: 'Добавьте ORBIT в приложение' })).toBeVisible()
    secret = (await dialog.locator('code').innerText()).replace(/\s/g, '')
    await dialog.getByLabel('Код из приложения').fill(totp(secret, START))
    await dialog.getByRole('button', { name: 'Включить' }).click()
    await expect(dialog.getByRole('listitem')).toHaveCount(10)
    codes = await dialog.getByRole('listitem').allInnerTexts()
    const [file] = await Promise.all([page.waitForEvent('download'), dialog.getByRole('button', { name: 'Скачать файлом' }).click()])
    expect(readFileSync(await file.path(), 'utf8')).toContain(codes[9]!)
    await dialog.getByRole('button', { name: 'Коды сохранены' }).click()
    await expect(page.getByText('Включён. Осталось 10 запасных кодов')).toBeVisible()
  })

  await test.step('the password alone is not enough any more', async () => {
    await at(later(5))
    await page.getByRole('navigation', { name: 'Настройки' }).getByRole('button', { name: 'Выйти' }).click()
    await signIn()
    await page.getByLabel('Код из приложения').fill('12345')
    await page.getByRole('button', { name: 'Войти' }).click()
    await expect(page.getByRole('alert')).toContainText('Код не подошёл')
    await page.getByLabel('Код из приложения').fill(totp(secret, later(5)))
    await page.getByRole('button', { name: 'Войти' }).click()
    await expect(page.getByRole('link', { name: 'Задачи' })).toBeVisible()
  })

  await test.step('without the phone a recovery code helps, and then it can be switched off', async () => {
    await page.goto('/settings/profile')
    await page.getByRole('navigation', { name: 'Настройки' }).getByRole('button', { name: 'Выйти' }).click()
    await signIn()
    await page.getByRole('button', { name: 'Телефона нет под рукой' }).click()
    await page.getByLabel('Запасной код').fill(codes[0]!)
    await page.getByRole('button', { name: 'Войти' }).click()
    await expect(page.getByRole('link', { name: 'Задачи' })).toBeVisible()
    await page.goto('/settings/profile')
    await expect(page.getByText('Осталось 9 запасных кодов')).toBeVisible()
    await page.getByRole('button', { name: 'Выключить', exact: true }).click()
    await page.getByRole('dialog').getByLabel('Пароль').fill('orbit-journey-1')
    await page.getByRole('dialog').getByLabel('Код из приложения или запасной').fill(codes[1]!)
    await page.getByRole('dialog').getByRole('button', { name: 'Выключить' }).click()
    await expect(page.getByRole('button', { name: 'Включить', exact: true })).toBeVisible()
  })
})
