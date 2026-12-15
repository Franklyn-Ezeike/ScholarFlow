import { expect, type Page } from '@playwright/test'

export async function startDemo(page: Page) {
  await page.goto('/login')
  await page.getByRole('button', { name: /Try the demo/ }).click()
  await expect(page.getByRole('heading', { name: /Good (morning|afternoon|evening)/ })).toBeVisible()
  await page.getByRole('link', { name: /sample data/i }).first().click()
  await expect(page.getByText('Sample data').first()).toBeVisible()
}

export async function register(page: Page) {
  const email = `e2e-${Date.now()}-${Math.floor(Math.random() * 1e6)}@example.com`
  await page.goto('/login')
  await page.getByRole('button', { name: 'Create an account' }).click()
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill('e2e-password-123')
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByRole('heading', { name: /Good (morning|afternoon|evening)/ })).toBeVisible()
}

export const tab = (page: Page, name: string) => page.getByRole('navigation', { name: 'Course sections' }).getByRole('link', { name, exact: true })
