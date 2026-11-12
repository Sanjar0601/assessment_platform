import client from './client'
import type {
  Group,
  Student,
  AssessmentAvailable,
  StartSessionResponse,
  StudentLoginResponse,
  SessionOut,
  JobResultOut,
  EventIn,
  EventsResponse,
  HeartbeatResponse,
  SessionResultOut,
} from '../types'

export async function getGroups(): Promise<Group[]> {
  const res = await client.get<Group[]>('/groups')
  return res.data
}

export async function getStudents(groupId: string): Promise<Student[]> {
  const res = await client.get<Student[]>(`/groups/${groupId}/students`)
  return res.data
}

export async function loginStudent(
  studentId: string,
  groupId: string,
): Promise<StudentLoginResponse> {
  const res = await client.post<StudentLoginResponse>('/auth/student', {
    student_id: studentId,
    group_id: groupId,
  })
  return res.data
}

export async function getAvailableAssessments(): Promise<AssessmentAvailable[]> {
  const res = await client.get<AssessmentAvailable[]>('/assessments/available')
  return res.data
}

export async function startSession(assessmentId: string): Promise<StartSessionResponse> {
  const res = await client.post<StartSessionResponse>(`/assessments/${assessmentId}/start`)
  return res.data
}

export async function getSession(sessionId: string): Promise<SessionOut> {
  const res = await client.get<SessionOut>(`/sessions/${sessionId}`)
  return res.data
}

export async function openTask(sessionId: string, taskId: string): Promise<void> {
  await client.post(`/sessions/${sessionId}/tasks/${taskId}/open`)
}

export async function saveDraft(
  sessionId: string,
  taskId: string,
  code: string,
): Promise<void> {
  await client.put(`/sessions/${sessionId}/tasks/${taskId}/draft`, { code })
}

export async function runCode(
  sessionId: string,
  taskId: string,
  code: string,
): Promise<{ job_id: string }> {
  const res = await client.post<{ job_id: string }>(
    `/sessions/${sessionId}/tasks/${taskId}/run`,
    { code },
  )
  return res.data
}

export async function submitCode(
  sessionId: string,
  taskId: string,
  code: string,
): Promise<{ job_id: string }> {
  const res = await client.post<{ job_id: string }>(
    `/sessions/${sessionId}/tasks/${taskId}/submit`,
    { code },
  )
  return res.data
}

export async function pollJob(jobId: string): Promise<JobResultOut> {
  const res = await client.get<JobResultOut>(`/jobs/${jobId}`)
  return res.data
}

export async function sendEvents(
  sessionId: string,
  events: EventIn[],
): Promise<EventsResponse> {
  const res = await client.post<EventsResponse>(`/sessions/${sessionId}/events`, { events })
  return res.data
}

export async function sendHeartbeat(
  sessionId: string,
  seq: number,
  fullscreen: boolean,
  focused: boolean,
  currentTaskId: string | null,
): Promise<HeartbeatResponse> {
  const res = await client.post<HeartbeatResponse>(`/sessions/${sessionId}/heartbeat`, {
    seq,
    fullscreen,
    focused,
    current_task_id: currentTaskId,
  })
  return res.data
}

export async function finishSession(sessionId: string): Promise<void> {
  await client.post(`/sessions/${sessionId}/finish`)
}

export async function getSessionResult(sessionId: string): Promise<SessionResultOut> {
  const res = await client.get<SessionResultOut>(`/sessions/${sessionId}/result`)
  return res.data
}
