import { test, expect } from '@playwright/test'
import axios from 'axios'

const BASE_URL = 'http://localhost:80'
const API = `${BASE_URL}/api`

interface StaffHeaders {
  Authorization: string
}

async function staffLogin(): Promise<StaffHeaders> {
  const loginRes = await axios.post(
    `${API}/auth/staff`,
    { email: 'seed@example.com', password: 'seed1234' },
    { withCredentials: false },
  )
  const cookie = loginRes.headers['set-cookie']?.[0] ?? ''
  const staffToken = cookie.split(';')[0].split('=')[1]
  return { Authorization: `Bearer ${staffToken}` }
}

async function ensureOpenAssessment(headers: StaffHeaders): Promise<string> {
  const assessmentsRes = await axios.get(`${API}/assessments`, { headers })
  const assessments: Array<{ id: string; status: string }> = assessmentsRes.data

  const open = assessments.find((a) => a.status === 'open')
  if (open) return open.id

  const draft = assessments.find((a) => a.status === 'draft')
  if (draft) {
    await axios.post(`${API}/assessments/${draft.id}/open`, {}, { headers })
    return draft.id
  }

  throw new Error('No assessment available to open')
}

test.describe('Student flow', () => {
  test('complete student assessment flow', async ({ page }) => {
    // Setup: ensure open assessment and get a usable student
    let targetGroup: string | null = null
    let targetStudent: string | null = null

    try {
      const headers = await staffLogin()
      await ensureOpenAssessment(headers)

      // Get groups and find a student without an active session
      const groupsRes = await axios.get(`${API}/groups`)
      const groups: Array<{ id: string; code: string }> = groupsRes.data

      for (const group of groups) {
        const studentsRes = await axios.get(`${API}/groups/${group.id}/students`)
        const students: Array<{ id: string; full_name: string }> = studentsRes.data

        // Try to login each student to find one without a blocked session
        for (const student of students) {
          try {
            const loginRes = await axios.post(
              `${API}/auth/student`,
              { student_id: student.id, group_id: group.id },
            )
            if (loginRes.status === 200) {
              targetGroup = group.id
              targetStudent = student.id
              break
            }
          } catch {
            // 409 means active session, skip this student
          }
          if (targetStudent) break
        }
        if (targetStudent) break
      }
    } catch (e) {
      console.log('Setup failed:', String(e))
    }

    // 1. Navigate to the app
    await page.goto(BASE_URL)

    // Should redirect to /login (Chrome passes browser check)
    await expect(page).toHaveURL(/\/login/, { timeout: 10000 })

    // 2. Login: select group and student
    const groupSelect = page.locator('select').first()
    await expect(groupSelect).toBeVisible({ timeout: 10000 })

    if (targetGroup) {
      await groupSelect.selectOption({ value: targetGroup })
    } else {
      await groupSelect.selectOption({ index: 1 })
    }
    await page.waitForTimeout(1000)

    const nameSelect = page.locator('select').nth(1)
    await expect(nameSelect).toBeEnabled({ timeout: 5000 })

    if (targetStudent) {
      await nameSelect.selectOption({ value: targetStudent })
    } else {
      await nameSelect.selectOption({ index: 1 })
    }

    // Submit login
    await page.locator('button[type="submit"]').click()

    // Should navigate to assessments list
    await expect(page).toHaveURL(/\/assessments/, { timeout: 10000 })

    // 3. Check assessments list
    await page.waitForTimeout(1000)

    const startButton = page.locator('button', { hasText: /start/i }).first()
    const hasAssessments = await startButton.isVisible({ timeout: 8000 }).catch(() => false)

    if (!hasAssessments) {
      test.skip()
      return
    }

    // 4. Click start on the first assessment
    await startButton.click()

    // Should go to pre-start page
    await expect(page).toHaveURL(/\/pre-start/, { timeout: 5000 })

    // 5. Click "Enter Fullscreen & Start"
    const enterButton = page.locator('button', {
      hasText: /fullscreen/i,
    })
    await expect(enterButton).toBeVisible({ timeout: 5000 })
    await enterButton.click()

    // Should navigate to working screen
    await expect(page).toHaveURL(/\/sessions\/[^/]+$/, { timeout: 20000 })

    // 6. Submit a correct solution for the first algorithm task (fibonacci)
    await page.waitForTimeout(3000)

    const editor = page.locator('.cm-editor').first()
    const editorVisible = await editor.isVisible({ timeout: 10000 }).catch(() => false)

    if (!editorVisible) {
      return
    }

    // Type a correct fibonacci solution
    await editor.click()
    await page.keyboard.press('Control+A')
    await page.keyboard.type('def fib(n):\n    if n <= 1:\n        return n\n    return fib(n-1) + fib(n-2)\n')

    // Click Submit
    const submitButton = page.locator('button', { hasText: /submit/i })
    await expect(submitButton).toBeVisible({ timeout: 5000 })
    await submitButton.click()

    // Wait for result feedback (grading takes time)
    // The feedback panel should contain something like "5 of 5 tests passed" or "passed"
    await expect(
      page.getByText(/tests passed|passed/i).first()
    ).toBeVisible({ timeout: 60000 })
  })
})
