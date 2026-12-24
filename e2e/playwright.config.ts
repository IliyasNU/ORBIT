import { defineConfig } from '@playwright/test'

// ORBIT_URL points the journeys at a server that is already running with ORBIT_ENV=test and ORBIT_SIGNUP=open.
const url = process.env.ORBIT_URL ?? 'http://localhost:8199'

export default defineConfig({
  testDir: './tests',
  timeout: 60_000,
  expect: { timeout: 8_000 },
  fullyParallel: true,
  workers: 3,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['github'], ['list']] : 'list',
  use: { baseURL: url, locale: 'ru-RU', timezoneId: 'Asia/Almaty', viewport: { width: 1440, height: 900 }, serviceWorkers: 'block', trace: process.env.CI ? 'retain-on-failure' : 'off' },
  webServer: process.env.ORBIT_URL ? undefined : {
    command: 'docker compose -p orbit-journeys -f ../docker-compose.yml -f compose.yml up --renew-anon-volumes',
    env: { ORBIT_PORT: '8199' }, url: `${url}/api/health`, timeout: 120_000, reuseExistingServer: true, gracefulShutdown: { signal: 'SIGTERM', timeout: 10_000 },
  },
})
