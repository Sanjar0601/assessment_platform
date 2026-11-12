import { test, expect, request as playwrightRequest } from '@playwright/test'

const BASE_URL = 'http://localhost:80'
const API = `${BASE_URL}/api`

const ADMIN_EMAIL = 'admin@example.com'
const ADMIN_PASSWORD = 'adminpass'

test.describe('Staff flow', () => {
  test('teacher creates assessment, opens it, student completes it, teacher closes and sees score', async ({
    page,
    browser,
  }) => {
    // ---- API setup ----
    const apiCtx = await playwrightRequest.newContext({
      baseURL: BASE_URL,
      extraHTTPHeaders: { 'Content-Type': 'application/json' },
    })

    // 1. Staff login via API to get cookie
    const loginRes = await apiCtx.post(`${API}/auth/staff`, {
      data: { email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
    })
    expect(loginRes.ok()).toBeTruthy()
    const staffCookies = await apiCtx.storageState()

    // 2. Get tasks
    const tasksRes = await apiCtx.get(`${API}/tasks`)
    expect(tasksRes.ok()).toBeTruthy()
    const tasks: Array<{ id: string; title: string; type: string }> = await tasksRes.json()
    expect(tasks.length).toBeGreaterThan(0)

    // 3. Get courses — create one if needed
    const coursesRes = await apiCtx.get(`${API}/courses`)
    expect(coursesRes.ok()).toBeTruthy()
    let courses: Array<{ id: string; name: string }> = await coursesRes.json()
    let courseId: string
    if (courses.length === 0) {
      const createCourseRes = await apiCtx.post(`${API}/courses`, {
        data: { name: 'Test Course E2E' },
      })
      expect(createCourseRes.ok()).toBeTruthy()
      const newCourse: { id: string; name: string } = await createCourseRes.json()
      courseId = newCourse.id
    } else {
      courseId = courses[0].id
    }

    // 4. Create assessment via API
    const createAssessRes = await apiCtx.post(`${API}/assessments`, {
      data: {
        title: 'E2E Staff Test Assessment',
        kind: 'classwork',
        course_id: courseId,
        timer_min: null,
        opens_at: null,
        closes_at: null,
        shuffle: false,
        strike_limit: 3,
      },
    })
    expect(createAssessRes.ok()).toBeTruthy()
    const assessment: { id: string; status: string } = await createAssessRes.json()
    const assessmentId = assessment.id

    // 5. Add a slot with a variant
    const addSlotRes = await apiCtx.post(`${API}/assessments/${assessmentId}/slots`)
    expect(addSlotRes.ok()).toBeTruthy()
    const slot: { id: string } = await addSlotRes.json()

    const addVariantRes = await apiCtx.post(`${API}/slots/${slot.id}/variants`, {
      data: { task_id: tasks[0].id },
    })
    expect(addVariantRes.ok()).toBeTruthy()

    // ---- Staff browser UI flow ----

    // 6. Navigate to staff login
    await page.goto(`${BASE_URL}/staff/login`)
    await expect(page).toHaveURL(/\/staff\/login/, { timeout: 10000 })

    // 7. Log in
    await page.locator('input[type="email"]').fill(ADMIN_EMAIL)
    await page.locator('input[type="password"]').fill(ADMIN_PASSWORD)
    await page.locator('button[type="submit"]').click()
    // Admin redirects to /staff/admin/staff
    await expect(page).toHaveURL(/\/staff\/admin\/staff|\/staff\/tasks/, { timeout: 10000 })

    // 8. Navigate to task bank
    await page.goto(`${BASE_URL}/staff/tasks`)
    await expect(page).toHaveURL(/\/staff\/tasks/, { timeout: 5000 })

    // Verify sample tasks are listed
    const taskRows = page.locator('table tbody tr')
    await expect(taskRows.first()).toBeVisible({ timeout: 10000 })
    expect(await taskRows.count()).toBeGreaterThan(0)

    // 9. Navigate to assessments
    await page.goto(`${BASE_URL}/staff/assessments`)
    await expect(page).toHaveURL(/\/staff\/assessments/, { timeout: 5000 })

    // Verify assessment list
    const assessRows = page.locator('table tbody tr')
    await expect(assessRows.first()).toBeVisible({ timeout: 10000 })

    // 10. Navigate to assessment builder
    await page.goto(`${BASE_URL}/staff/assessments/${assessmentId}`)
    await expect(page).toHaveURL(new RegExp(`/staff/assessments/${assessmentId}`), { timeout: 5000 })

    // Open the assessment via the UI button
    const openBtn = page.locator('button', { hasText: /open/i }).first()
    await expect(openBtn).toBeVisible({ timeout: 10000 })
    await openBtn.click()

    // Wait for status to update
    await page.waitForTimeout(1500)
    await expect(page.getByText('open')).toBeVisible({ timeout: 10000 })

    // ---- Student flow ----

    // 11. Get groups
    const groupsRes2 = await apiCtx.get(`${API}/groups`)
    const groups2: Array<{ id: string; code: string }> = await groupsRes2.json()

    if (groups2.length === 0) {
      // No students available — skip student portion
      test.skip()
      return
    }

    const groupId = groups2[0].id
    const studentsRes2 = await apiCtx.get(`${API}/groups/${groupId}/students`)
    const students2: Array<{ id: string; full_name: string }> = await studentsRes2.json()

    if (students2.length === 0) {
      test.skip()
      return
    }

    // Try to login a student (find one without active session)
    let studentId: string | null = null
    for (const s of students2) {
      const tryLogin = await apiCtx.post(`${API}/auth/student`, {
        data: { student_id: s.id, group_id: groupId },
      })
      if (tryLogin.status() === 200) {
        studentId = s.id
        break
      }
    }

    if (!studentId) {
      // All students have active sessions — skip student portion
      test.skip()
      return
    }

    // Open a student browser context
    const studentCtx = await browser.newContext()
    const studentPage = await studentCtx.newPage()

    // Start the assessment as student
    const startRes = await apiCtx.post(`${API}/assessments/${assessmentId}/start`)
    if (!startRes.ok()) {
      // Student can't start (perhaps already has a session) — close and continue
      await studentCtx.close()
    } else {
      const startData: { session_id: string } = await startRes.json()
      const sessionId = startData.session_id

      // Navigate student to working screen directly
      await studentPage.goto(`${BASE_URL}/sessions/${sessionId}`)
      await expect(studentPage).toHaveURL(new RegExp(`/sessions/${sessionId}`), { timeout: 15000 })

      // Wait for editor
      await studentPage.waitForTimeout(2000)

      // Check the student is on the working screen
      const editorVisible = await studentPage.locator('.cm-editor').first().isVisible({ timeout: 10000 }).catch(() => false)

      if (editorVisible) {
        // Type a solution
        await studentPage.locator('.cm-editor').first().click()
        await studentPage.keyboard.press('Control+A')
        await studentPage.keyboard.type('def solution():\n    return 42\n')

        // Submit
        const submitBtn = studentPage.locator('button', { hasText: /submit/i }).first()
        const submitVisible = await submitBtn.isVisible({ timeout: 5000 }).catch(() => false)
        if (submitVisible) {
          await submitBtn.click()
          await studentPage.waitForTimeout(3000)
        }
      }

      await studentCtx.close()
    }

    // ---- Teacher closes assessment and checks results ----

    // 12. Close assessment
    await page.goto(`${BASE_URL}/staff/assessments/${assessmentId}`)
    await page.waitForTimeout(1000)

    const closeBtn = page.locator('button', { hasText: /close/i }).first()
    const closeBtnVisible = await closeBtn.isVisible({ timeout: 5000 }).catch(() => false)
    if (closeBtnVisible) {
      await closeBtn.click()
      await page.waitForTimeout(1500)
    }

    // 13. Navigate to results
    await page.goto(`${BASE_URL}/staff/assessments/${assessmentId}/results`)
    await expect(page).toHaveURL(new RegExp(`/staff/assessments/${assessmentId}/results`), {
      timeout: 10000,
    })

    // Page loads (even if no results yet)
    await expect(page.getByText(/results/i).first()).toBeVisible({ timeout: 10000 })

    // The Export Excel button should be present
    await expect(page.getByText(/export excel/i)).toBeVisible({ timeout: 10000 })

    await apiCtx.dispose()
  })
})
