import { defineConfig, devices } from '@playwright/test'

/** Starts the real API (offline mode, demo on) and the Vite dev server. Needs Postgres+pgvector (DATABASE_URL). */
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : 'list',
  use: { baseURL: 'http://localhost:5173', trace: 'retain-on-failure', screenshot: 'only-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      command: 'uv run alembic upgrade head && uv run uvicorn scholarflow.main:app --port 8000',
      cwd: '../api',
      url: 'http://localhost:8000/health',
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
      env: { DEMO_MODE: 'true', LLM_PROVIDER: 'heuristic', EMBEDDING_PROVIDER: 'hashing', ENV: 'dev', RATE_LIMIT_DEFAULT_PER_MIN: '100000', RATE_LIMIT_AI_PER_MIN: '100000', RATE_LIMIT_UPLOAD_PER_MIN: '100000' },
    },
    { command: 'npm run dev -- --port 5173', url: 'http://localhost:5173', reuseExistingServer: !process.env.CI, timeout: 60_000 },
  ],
})
