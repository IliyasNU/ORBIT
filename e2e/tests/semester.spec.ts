import { documents, expect, minutes, test } from './helpers'

test('five syllabi, a roadmap, a project and a timetable become a semester plan', async ({ page, api, at }) => {
  await at(api.now)
  await page.goto('/')
  const toggle = page.getByRole('button', { name: 'Создать аккаунт', exact: true })
  if (!(await page.getByLabel('Как к вам обращаться').isVisible())) await toggle.last().click()
  await page.getByLabel('Как к вам обращаться').fill('Данияр')
  await page.getByLabel('Почта').fill(`daniyar-${crypto.randomUUID().slice(0, 8)}@example.org`)
  await page.getByLabel('Пароль').fill('orbit-journey-1')
  await page.locator('form').getByRole('button', { name: 'Создать аккаунт' }).first().click()

  await expect(page.getByRole('heading', { name: 'Здравствуйте, Данияр' })).toBeVisible()
  await page.getByText('Курсы и буткемп').click()
  await page.getByRole('button', { name: 'Дальше' }).click()

  await page.locator('input[type=file]').first().setInputFiles(documents)
  const rows = page.locator('main [role=button][aria-expanded]')
  await expect(rows).toHaveCount(8, { timeout: 30_000 })
  await expect(rows.filter({ hasText: 'Силлабус' })).toHaveCount(5)
  await expect(rows.filter({ hasText: 'MATH 162' })).toContainText('8 сроков')

  // Whatever was understood can be corrected before anything is created.
  await rows.filter({ hasText: 'MATH 162' }).click()
  await page.getByRole('checkbox').first().click()
  await expect(rows.filter({ hasText: 'MATH 162' })).toContainText('7 сроков')
  await rows.filter({ hasText: 'MATH 162' }).click()
  await page.getByRole('button', { name: 'Добавить и дальше' }).click()

  await expect(page.getByRole('heading', { name: 'Ваш ритм' })).toBeVisible({ timeout: 20_000 })  // eight documents are being added
  await page.getByText('Вечером', { exact: true }).click()
  await page.getByRole('button', { name: 'Собрать план' }).click()

  await expect(page).toHaveURL(/\/plan/)
  await expect(page.getByRole('heading', { name: 'Предложение' }).last()).toBeVisible()
  const draft = await api.get('/api/plan/draft')
  await page.getByRole('button', { name: 'Принять' }).click()
  await expect(page.getByText('План принят')).toBeVisible()

  // The workspace holds what the documents say, once.
  const courses = await api.get('/api/courses')
  expect(courses.filter((c: any) => /^(MATH|CSCI|PHYS|WCS)/.test(c.code))).toHaveLength(5)
  const projects = await api.get('/api/projects')
  expect(projects.map((p: any) => p.kind).sort()).toEqual(['project', 'roadmap'])
  const tasks = await api.get('/api/tasks?status=open&limit=500')
  expect((tasks.items ?? tasks).length).toBeGreaterThan(100)

  // The plan is one that a person can follow.
  const blocks = await api.blocks('2027-01-18', '2027-02-01')
  const events = (await api.events('2027-01-18', '2027-02-01')).filter((e: any) => e.busy && !e.all_day)
  expect(blocks.length).toBe(draft.blocks.length)
  expect(blocks.length).toBeGreaterThan(15)
  const due = new Map((tasks.items ?? tasks).map((t: any) => [t.id, t.due_date]))
  const perDay = new Map<string, number>()
  for (const b of blocks) {
    expect(events.find((e: any) => e.start_at < b.end_at && b.start_at < e.end_at), `${b.title} collides with an event`).toBeUndefined()
    expect(blocks.find((x: any) => x.id !== b.id && x.start_at < b.end_at && b.start_at < x.end_at), `${b.title} overlaps another block`).toBeUndefined()
    if (due.get(b.task_id)) expect(b.end_at.slice(0, 10) <= (due.get(b.task_id) as string), `${b.title} is planned after its deadline`).toBeTruthy()
    const day = new Date(Date.parse(b.start_at) + 5 * 3600e3).toISOString().slice(0, 10)
    perDay.set(day, (perDay.get(day) ?? 0) + minutes(b.start_at, b.end_at))
  }
  for (const [day, sum] of perDay) expect(sum, `${day} is overfilled`).toBeLessThanOrEqual(4 * 60 * 1.25)

  // The same plan is visible as a semester, a week, a day and in the courses.
  await page.goto('/plan?view=term')
  await expect(page.getByText('Нагрузка по неделям')).toBeVisible()
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Понедельник, 18 января' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Расписание' })).toBeVisible()
  await page.goto('/courses')
  await expect(page.getByText('Data Structures and Algorithms').last()).toBeVisible()
})
