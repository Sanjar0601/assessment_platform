export interface Group {
  id: string
  code: string
}

export interface Student {
  id: string
  full_name: string
}

export interface AssessmentAvailable {
  id: string
  title: string
  kind: string
  timer_min: number | null
  opens_at: string | null
  closes_at: string | null
}

export interface StartSessionResponse {
  session_id: string
}

export interface StudentLoginResponse {
  student_id: string
  session_id: string
}

export interface VisibleTest {
  args: unknown[] | null
  expected: unknown
}

export interface SessionTask {
  id: string
  order_index: number
  type: string
  title: string
  statement: string
  function_name: string | null
  function_params: string | null
  attempts_left: number | null
  locked: boolean
  draft_code: string
  visible_tests: VisibleTest[]
  attempt_mode: string
}

export interface SessionOut {
  id: string
  status: string
  ends_at: string | null
  paused: boolean
  tasks: SessionTask[]
}

export interface JobResultOut {
  status: string
  result: Record<string, unknown> | null
}

export interface EventIn {
  type: string
  client_ts?: string
  details?: Record<string, unknown>
}

export interface EventsResponse {
  recorded: number
  strikes: number
  terminated: boolean
}

export interface HeartbeatResponse {
  paused: boolean
  terminated: boolean
}

export interface TaskResultOut {
  task_id: string
  title: string
  score: number | null
  attempts_used: number
}

export interface IncidentOut {
  incident_no: number
  type: string
  server_ts: string
  details: Record<string, unknown> | null
}

export interface SessionResultOut {
  session_id: string
  status: string
  tasks: TaskResultOut[]
  final_score: number | null
  is_retake: boolean
  incidents: IncidentOut[] | null
}
