import { expect, test } from '@playwright/test'
import { register, startDemo, tab } from './helpers'

const NOTES = `# Photosynthesis

Photosynthesis is the process by which plants convert light energy into chemical energy stored in glucose. It takes place in the chloroplasts, which contain chlorophyll.

## Calvin Cycle

The Calvin cycle takes place in the stroma. It uses ATP and NADPH to fix carbon dioxide into sugar. The enzyme RuBisCO catalyzes carbon fixation.
`

test('unauthenticated users are redirected to login', async ({ page }) => {
  await page.goto('/courses')
  await expect(page).toHaveURL(/\/login/)
})

test('upload a document, watch it index, search it, and ask the tutor with a verifiable citation', async ({ page }) => {
  await register(page)
  await page.getByRole('link', { name: 'All courses' }).click()
  await page.getByRole('button', { name: 'New course' }).click()
  await page.getByLabel('Name').fill('Biology 101')
  await page.getByRole('button', { name: 'Create course' }).click()
  await page.getByRole('link', { name: 'Biology 101' }).first().click()
  await tab(page, 'Documents').click()
  await page.getByTestId('file-input').setInputFiles({ name: 'photosynthesis.md', mimeType: 'text/markdown', buffer: Buffer.from(NOTES) })
  await expect(page.getByText('Indexed')).toBeVisible()
  await page.getByLabel('Search query').fill('Where does the Calvin cycle happen?')
  await page.getByRole('button', { name: 'Search' }).click()
  await expect(page.getByText('stroma').first()).toBeVisible()

  await tab(page, 'Tutor').click()
  await page.getByRole('radio', { name: 'Direct' }).click()
  await page.getByLabel('Message the tutor').fill('Where does the Calvin cycle take place?')
  await page.keyboard.press('Enter')
  const chip = page.getByRole('button', { name: /^S1$/ }).first()
  await expect(chip).toBeVisible()
  await chip.click()
  await expect(page.getByRole('dialog')).toContainText('stroma')
  await page.keyboard.press('Escape')
  // Unrelated question: the tutor must decline rather than invent a source
  await page.getByLabel('Message the tutor').fill('Who painted the Mona Lisa?')
  await page.keyboard.press('Enter')
  await expect(page.getByText(/couldn.t find anything/i)).toBeVisible()
})

test('rejects an invalid upload with a helpful message', async ({ page }) => {
  await register(page)
  await page.getByRole('link', { name: 'All courses' }).click()
  await page.getByRole('button', { name: 'New course' }).click()
  await page.getByLabel('Name').fill('Bad uploads')
  await page.getByRole('button', { name: 'Create course' }).click()
  await page.getByRole('link', { name: 'Bad uploads' }).first().click()
  await tab(page, 'Documents').click()
  await page.getByTestId('file-input').setInputFiles({ name: 'fake.pdf', mimeType: 'application/pdf', buffer: Buffer.from('this is not a pdf') })
  await expect(page.getByText(/not a valid PDF/i)).toBeVisible()
})

test('demo: review a flashcard, take a practice exam, see mastery and analytics update', async ({ page }) => {
  await startDemo(page)
  await tab(page, 'Flashcards').click()
  const card = page.getByRole('button', { name: 'Show answer' })
  if (await card.isVisible().catch(() => false)) {
    await card.click()
    await page.getByRole('button', { name: /^Good/ }).click()
  }
  await tab(page, 'Exams').click()
  await page.getByRole('button', { name: 'Generate exam' }).click()
  await page.getByRole('button', { name: 'Start exam' }).click()
  for (const opt of await page.getByRole('radio', { name: /^A/ }).all()) await opt.click()
  page.once('dialog', (d) => d.accept())
  await page.getByRole('button', { name: 'Submit' }).click()
  await expect(page.getByText('Score')).toBeVisible()
  await tab(page, 'Mastery').click()
  await expect(page.getByText('Topics (weakest first)')).toBeVisible()
  await tab(page, 'Analytics').click()
  await expect(page.getByText('Assessment performance')).toBeVisible()
})

test('demo: knowledge graph renders and a concept shows its source passages', async ({ page }) => {
  await startDemo(page)
  await tab(page, 'Graph').click()
  const node = page.locator('.react-flow__node').first()
  await expect(node).toBeVisible()
  await node.click()
  await expect(page.getByRole('complementary', { name: 'Concept details' })).toContainText('Source passages')
})

test('theme toggle persists across reload', async ({ page }) => {
  await startDemo(page)
  await page.getByRole('button', { name: 'Account menu' }).click()
  await page.getByRole('menuitem', { name: 'dark' }).click()
  await expect(page.locator('html')).toHaveClass(/dark/)
  await page.reload()
  await expect(page.locator('html')).toHaveClass(/dark/)
})
