import client from './client'

// ---- Types ----

export interface StaffUser {
  id: string
  email: string
  full_name: string
  role: 'admin' | 'teacher'
}

export interface StaffLoginResponse {
  id: string
  role: 'admin' | 'teacher'
  full_name: string
}

export interface TaskOut {
  id: string
  title: string
  type: 'algorithm' | 'theoretical'
  author_id: string
  author_name?: string
  statement: string
  function_name?: string | null
  function_params?: string | null
  compare_mode?: 'exact' | 'unordered' | 'float' | null
  attempt_mode: 'limited' | 'unlimited'
  max_attempts?: number | null
  time_best?: number | null
  time_avg?: number | null
  time_worst?: number | null
  test_time_limit: number
  checks?: TheoreticalChecks | null
}

export interface TheoreticalChecks {
  stdin?: string | null
  expected_stdout?: string | null
  ast?: AstRule[] | null
}

export interface AstRule {
  rule: string
  name?: string
  value?: number
}

export interface TestCaseOut {
  id: string
  args: unknown[] | null
  expected: unknown
  visible: boolean
  position: number
}

export interface TestCaseIn {
  args: unknown[] | null
  expected: unknown
  visible: boolean
  position: number
}

export interface TaskIn {
  title: string
  type: 'algorithm' | 'theoretical'
  statement: string
  function_name?: string | null
  function_params?: string | null
  compare_mode?: 'exact' | 'unordered' | 'float' | null
  attempt_mode: 'limited' | 'unlimited'
  max_attempts?: number | null
  time_best?: number | null
  time_avg?: number | null
  time_worst?: number | null
  test_time_limit?: number
  checks?: TheoreticalChecks | null
  tests?: TestCaseIn[]
}

export interface CourseOut {
  id: string
  name: string
  owner_id: string
  owner_name?: string
}

export interface GroupOut {
  id: string
  code: string
}

export interface AssessmentOut {
  id: string
  title: string
  kind: 'classwork' | 'quiz' | 'midterm'
  course_id: string
  course_name?: string
  timer_min?: number | null
  opens_at?: string | null
  closes_at?: string | null
  shuffle: boolean
  strike_limit: number
  strike_settings?: Record<string, string> | null
  status: 'draft' | 'open' | 'paused' | 'closed'
}

export interface AssessmentIn {
  title: string
  kind: 'classwork' | 'quiz' | 'midterm'
  course_id: string
  timer_min?: number | null
  opens_at?: string | null
  closes_at?: string | null
  shuffle: boolean
  strike_limit: number
  strike_settings?: Record<string, string> | null
}

export interface SlotOut {
  id: string
  position: number
  variants: SlotVariantOut[]
}

export interface SlotVariantOut {
  id: string
  snapshot_id: string
  task_title?: string
}

export interface LiveStudentRow {
  session_id: string
  student_id: string
  full_name: string
  status: string
  current_task?: string | null
  strikes: number
  last_heartbeat_at?: string | null
  flags: string[]
  score?: number | null
}

export interface LiveBoardData {
  status: string
  students: LiveStudentRow[]
}

export interface ResultTaskScore {
  task_id: string
  title: string
  score: number | null
}

export interface ResultStudentRow {
  session_id: string
  student_id: string
  full_name: string
  group: string
  status: string
  tasks: ResultTaskScore[]
  final_score: number | null
  is_retake: boolean
  is_terminated: boolean
}

export interface AssessmentResults {
  assessment_id: string
  task_titles: string[]
  students: ResultStudentRow[]
}

export interface SubmissionOut {
  id: string
  kind: string
  code: string
  passed?: number | null
  total?: number | null
  feedback: Record<string, unknown> | null
  status: string
  created_at: string
}

export interface SessionTaskDetail {
  session_task_id: string
  title: string
  submissions: SubmissionOut[]
}

export interface EventOut {
  id: string
  type: string
  client_ts?: string | null
  server_ts: string
  incident_no?: number | null
  is_strike: boolean
  details?: Record<string, unknown> | null
}

export interface SessionDetail {
  session_id: string
  student_name: string
  tasks: SessionTaskDetail[]
  events: EventOut[]
}

export interface ViolationRow {
  session_id: string
  student_name: string
  event_type: string
  server_ts: string
  incident_no?: number | null
  is_strike: boolean
}

export interface ViolationLog {
  violations: ViolationRow[]
}

// ---- Auth ----

export async function loginStaff(
  email: string,
  password: string,
): Promise<StaffLoginResponse> {
  const res = await client.post<StaffLoginResponse>('/auth/staff', { email, password })
  return res.data
}

export async function logoutStaff(): Promise<void> {
  await client.post('/auth/staff/logout')
}

// ---- Tasks ----

export async function getTasks(): Promise<TaskOut[]> {
  const res = await client.get<TaskOut[]>('/tasks')
  return res.data
}

export async function getTask(id: string): Promise<TaskOut> {
  const res = await client.get<TaskOut>(`/tasks/${id}`)
  return res.data
}

export async function getTaskTestCases(id: string): Promise<TestCaseOut[]> {
  const res = await client.get<TestCaseOut[]>(`/tasks/${id}/tests`)
  return res.data
}

export async function createTask(data: TaskIn): Promise<TaskOut> {
  const res = await client.post<TaskOut>('/tasks', data)
  return res.data
}

export async function updateTask(id: string, data: TaskIn): Promise<TaskOut> {
  const res = await client.put<TaskOut>(`/tasks/${id}`, data)
  return res.data
}

export async function deleteTask(id: string): Promise<void> {
  await client.delete(`/tasks/${id}`)
}

export async function importTasks(file: File): Promise<{ imported: number; errors: string[] }> {
  const text = await file.text()
  const json = JSON.parse(text)
  const res = await client.post<{ imported: number; errors: string[] }>('/tasks/import', json)
  return res.data
}

// ---- Courses ----

export async function getCourses(): Promise<CourseOut[]> {
  const res = await client.get<CourseOut[]>('/courses')
  return res.data
}

export async function createCourse(name: string): Promise<CourseOut> {
  const res = await client.post<CourseOut>('/courses', { name })
  return res.data
}

export async function enrollGroup(courseId: string, groupId: string): Promise<void> {
  await client.post(`/courses/${courseId}/enroll`, { group_id: groupId })
}

export async function unenrollGroup(courseId: string, groupId: string): Promise<void> {
  await client.delete(`/courses/${courseId}/groups/${groupId}`)
}

export async function getCourseGroups(courseId: string): Promise<GroupOut[]> {
  const res = await client.get<GroupOut[]>(`/courses/${courseId}/groups`)
  return res.data
}

// ---- Assessments ----

export async function getAssessments(): Promise<AssessmentOut[]> {
  const res = await client.get<AssessmentOut[]>('/assessments')
  return res.data
}

export async function getAssessment(id: string): Promise<AssessmentOut> {
  const res = await client.get<AssessmentOut>(`/assessments/${id}`)
  return res.data
}

export async function createAssessment(data: AssessmentIn): Promise<AssessmentOut> {
  const res = await client.post<AssessmentOut>('/assessments', data)
  return res.data
}

export async function updateAssessment(id: string, data: AssessmentIn): Promise<AssessmentOut> {
  const res = await client.put<AssessmentOut>(`/assessments/${id}`, data)
  return res.data
}

export async function getSlots(assessmentId: string): Promise<SlotOut[]> {
  const res = await client.get<SlotOut[]>(`/assessments/${assessmentId}/slots`)
  return res.data
}

export async function addSlot(assessmentId: string, position?: number): Promise<SlotOut> {
  const res = await client.post<SlotOut>(`/assessments/${assessmentId}/slots`, { position: position ?? 1 })
  return res.data
}

export async function addVariant(assessmentId: string, slotId: string, taskId: string): Promise<SlotVariantOut> {
  const res = await client.post<SlotVariantOut>(`/assessments/${assessmentId}/slots/${slotId}/variants`, { task_id: taskId })
  return res.data
}

export async function removeVariant(assessmentId: string, slotId: string, variantId: string): Promise<void> {
  await client.delete(`/assessments/${assessmentId}/slots/${slotId}/variants/${variantId}`)
}

export async function openAssessment(id: string): Promise<void> {
  await client.post(`/assessments/${id}/open`)
}

export async function pauseAssessment(id: string): Promise<void> {
  await client.post(`/assessments/${id}/pause`)
}

export async function resumeAssessment(id: string): Promise<void> {
  await client.post(`/assessments/${id}/resume`)
}

export async function extendAssessment(id: string, minutes: number): Promise<void> {
  await client.post(`/assessments/${id}/extend`, { minutes })
}

export async function closeAssessment(id: string): Promise<void> {
  await client.post(`/assessments/${id}/close`)
}

// ---- Live Board ----

export async function getLiveBoard(assessmentId: string): Promise<LiveBoardData> {
  const res = await client.get<LiveBoardData>(`/assessments/${assessmentId}/live`)
  return res.data
}

// ---- Session actions ----

export async function restoreSession(
  sessionId: string,
  reason: string,
  newTimerMin?: number | null,
): Promise<void> {
  await client.post(`/sessions/${sessionId}/restore`, {
    reason,
    new_timer_min: newTimerMin ?? null,
  })
}

export async function terminateSession(sessionId: string): Promise<void> {
  await client.post(`/sessions/${sessionId}/terminate`)
}

export async function releaseStudent(studentId: string): Promise<void> {
  await client.post(`/students/${studentId}/release`)
}

export async function createRetake(assessmentId: string, studentIds: string[]): Promise<void> {
  await client.post(`/assessments/${assessmentId}/retake`, { student_ids: studentIds })
}

// ---- Results ----

export async function getResults(assessmentId: string): Promise<AssessmentResults> {
  const res = await client.get<AssessmentResults>(`/assessments/${assessmentId}/results`)
  return res.data
}

export function getResultsXlsxUrl(assessmentId: string): string {
  return `/api/assessments/${assessmentId}/results.xlsx`
}

export async function getSessionDetail(sessionId: string): Promise<SessionDetail> {
  const res = await client.get<SessionDetail>(`/sessions/${sessionId}/detail`)
  return res.data
}

export async function getViolationLog(assessmentId: string): Promise<ViolationLog> {
  const res = await client.get<ViolationLog>(`/assessments/${assessmentId}/violations`)
  return res.data
}

// ---- Admin ----

export async function getStaffUsers(): Promise<StaffUser[]> {
  const res = await client.get<StaffUser[]>('/admin/staff')
  return res.data
}

export async function createStaffUser(data: {
  email: string
  password: string
  full_name: string
  role: 'admin' | 'teacher'
}): Promise<StaffUser> {
  const res = await client.post<StaffUser>('/admin/staff', data)
  return res.data
}

export async function updateStaffUser(
  id: string,
  data: { email: string; full_name: string; role: 'admin' | 'teacher' },
): Promise<StaffUser> {
  const res = await client.put<StaffUser>(`/admin/staff/${id}`, data)
  return res.data
}

export async function deleteStaffUser(id: string): Promise<void> {
  await client.delete(`/admin/staff/${id}`)
}

export async function getGroups(): Promise<GroupOut[]> {
  const res = await client.get<GroupOut[]>('/groups')
  return res.data
}

export async function createGroup(code: string): Promise<GroupOut> {
  const res = await client.post<GroupOut>('/admin/groups', { code })
  return res.data
}

export async function importStudentsCsv(file: File): Promise<{ imported: number; errors: string[] }> {
  const text = await file.text()
  const res = await client.post<{ groups_created: number; students_created: number; students_updated: number }>(
    '/admin/groups/import',
    text,
    { headers: { 'Content-Type': 'text/csv' } },
  )
  return { imported: res.data.students_created, errors: [] }
}
