import { useState, useEffect, useRef, useCallback } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import CodeMirror from '@uiw/react-codemirror'
import { python } from '@codemirror/lang-python'
import { oneDark } from '@codemirror/theme-one-dark'
import { EditorView } from '@codemirror/view'
import type { ViewUpdate } from '@codemirror/view'
import {
  getSession,
  openTask,
  saveDraft,
  runCode,
  submitCode,
  pollJob,
  sendEvents,
  finishSession,
} from '../api/student'
import { startGuard } from '../guard'
import Overlay from '../components/Overlay'
import type { SessionOut, SessionTask } from '../types'

function getInitialCode(task: SessionTask): string {
  if (task.draft_code) return task.draft_code
  if (task.type === 'algorithm' && task.function_name) {
    const params = task.function_params || ''
    return `def ${task.function_name}(${params}):\n    # Write your code here\n    pass\n`
  }
  return ''
}

function formatTime(seconds: number): string {
  if (seconds < 0) seconds = 0
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = seconds % 60
  if (h > 0) {
    return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
  }
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

interface FeedbackState {
  loading: boolean
  text: string
  kind: 'none' | 'run' | 'submit'
}

export default function WorkingScreen() {
  const { t } = useTranslation()
  const { id: sessionId } = useParams<{ id: string }>()
  const navigate = useNavigate()

  const [session, setSession] = useState<SessionOut | null>(null)
  const [currentTaskId, setCurrentTaskId] = useState<string | null>(null)
  const [code, setCode] = useState('')
  const [feedback, setFeedback] = useState<FeedbackState>({
    loading: false,
    text: '',
    kind: 'none',
  })
  const [overlayVisible, setOverlayVisible] = useState(false)
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null)
  const [lastSavedLabel, setLastSavedLabel] = useState('')
  const [terminated, setTerminated] = useState(false)

  const codeRef = useRef(code)
  const currentTaskIdRef = useRef<string | null>(null)
  const autosaveTimerRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const pollTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const guardCleanupRef = useRef<(() => void) | null>(null)

  codeRef.current = code

  const currentTask: SessionTask | null =
    session?.tasks.find((t) => t.id === currentTaskId) ?? null

  // Update ref whenever currentTaskId changes
  useEffect(() => {
    currentTaskIdRef.current = currentTaskId
  }, [currentTaskId])

  const handleTerminated = useCallback(() => {
    setTerminated(true)
    if (sessionId) {
      navigate(`/sessions/${sessionId}/result`)
    }
  }, [navigate, sessionId])

  // Load session
  useEffect(() => {
    if (!sessionId) return

    async function load() {
      const s = await getSession(sessionId!)
      setSession(s)

      if (s.status === 'terminated') {
        navigate(`/sessions/${sessionId}/result`, { replace: true })
        return
      }

      // Pick first task
      if (s.tasks.length > 0) {
        const first = s.tasks[0]
        setCurrentTaskId(first.id)
        setCode(getInitialCode(first))
        await openTask(sessionId!, first.id)
      }

      // Set timer
      if (s.ends_at) {
        const diff = Math.round((new Date(s.ends_at).getTime() - Date.now()) / 1000)
        setSecondsLeft(diff)
      }
    }

    load().catch((err: unknown) => {
      if (
        err &&
        typeof err === 'object' &&
        'response' in err &&
        (err as { response?: { status?: number } }).response?.status === 401
      ) {
        navigate('/login', { replace: true })
      }
    })
  }, [sessionId, navigate])

  // Start guard
  useEffect(() => {
    if (!sessionId) return

    guardCleanupRef.current = startGuard(
      sessionId,
      handleTerminated,
      () => currentTaskIdRef.current,
    )

    return () => {
      guardCleanupRef.current?.()
    }
  }, [sessionId, handleTerminated])

  // Fullscreen/focus overlay
  useEffect(() => {
    const checkOverlay = () => {
      const inFs = !!document.fullscreenElement
      const focused = document.hasFocus()
      setOverlayVisible(!inFs || !focused)
    }

    document.addEventListener('fullscreenchange', checkOverlay)
    window.addEventListener('focus', checkOverlay)
    window.addEventListener('blur', checkOverlay)

    return () => {
      document.removeEventListener('fullscreenchange', checkOverlay)
      window.removeEventListener('focus', checkOverlay)
      window.removeEventListener('blur', checkOverlay)
    }
  }, [])

  // Timer countdown - only start once when secondsLeft first becomes non-null
  const timerStartedRef = useRef(false)
  useEffect(() => {
    if (secondsLeft === null) return
    if (timerStartedRef.current) return
    timerStartedRef.current = true

    const interval = setInterval(() => {
      setSecondsLeft((prev) => {
        if (prev === null || prev <= 0) {
          clearInterval(interval)
          return 0
        }
        return prev - 1
      })
    }, 1000)

    return () => clearInterval(interval)
  }, [secondsLeft])

  // Autosave every 10s
  useEffect(() => {
    if (!sessionId || !currentTaskId) return

    autosaveTimerRef.current = setInterval(async () => {
      try {
        await saveDraft(sessionId, currentTaskId, codeRef.current)
        setLastSavedLabel(t('session.autosaved'))
      } catch {
        // silent
      }
    }, 10000)

    return () => {
      if (autosaveTimerRef.current) clearInterval(autosaveTimerRef.current)
    }
  }, [sessionId, currentTaskId, t])

  // Poll for session paused/status changes
  useEffect(() => {
    if (!sessionId) return

    const interval = setInterval(async () => {
      try {
        const s = await getSession(sessionId)
        setSession(s)
        if (s.status === 'terminated') {
          navigate(`/sessions/${sessionId}/result`)
        }
        if (s.ends_at) {
          const diff = Math.round((new Date(s.ends_at).getTime() - Date.now()) / 1000)
          setSecondsLeft(diff)
        }
      } catch {
        // silent
      }
    }, 5000)

    return () => clearInterval(interval)
  }, [sessionId, navigate])

  async function handleSelectTask(task: SessionTask) {
    if (!sessionId) return
    // Save current draft first
    if (currentTaskId && codeRef.current) {
      saveDraft(sessionId, currentTaskId, codeRef.current).catch(() => undefined)
    }
    setCurrentTaskId(task.id)
    setCode(getInitialCode(task))
    setFeedback({ loading: false, text: '', kind: 'none' })
    await openTask(sessionId, task.id)
  }

  async function pollUntilDone(jobId: string): Promise<Record<string, unknown>> {
    for (let i = 0; i < 120; i++) {
      await new Promise<void>((resolve) => {
        pollTimerRef.current = setTimeout(resolve, 1000)
      })
      const res = await pollJob(jobId)
      if (res.status === 'done' || res.status === 'error') {
        return res.result ?? {}
      }
    }
    return { error: 'Timed out waiting for result' }
  }

  function formatJobResult(result: Record<string, unknown>, kind: 'run' | 'submit'): string {
    if (result.error) return String(result.error)

    const passed = result.passed as number | undefined
    const total = result.total as number | undefined
    const feedback = result.feedback as Record<string, unknown> | undefined

    if (kind === 'run') {
      // Run: visible tests result (algorithm only)
      if (passed !== undefined && total !== undefined) {
        if (passed === total) {
          return t('session.feedback_all_visible_passed', { passed, total })
        }
        return t('session.feedback_visible_tests', { passed, total })
      }
    } else {
      // Submit
      if (currentTask?.type === 'algorithm') {
        if (passed !== undefined && total !== undefined) {
          if (passed === total) {
            return t('session.feedback_all_passed', { passed, total })
          }
          return t('session.feedback_tests_passed', { passed, total })
        }
      } else {
        // Theoretical submit
        if (feedback) {
          const status = feedback.status as string | undefined
          const error = feedback.error as string | undefined
          if (status === 'pass') {
            return t('session.feedback_passed')
          }
          if (status === 'timeout') {
            return t('session.feedback_timeout')
          }
          if (error) {
            return t('session.feedback_failed') + ': ' + error
          }
          return t('session.feedback_failed')
        }
        // Fallback: use top-level passed/total
        if (passed !== undefined && total !== undefined) {
          if (passed >= total) {
            return t('session.feedback_passed')
          }
          return t('session.feedback_failed')
        }
      }
    }
    // Final fallback — should not happen
    return passed !== undefined && total !== undefined
      ? `${passed} / ${total}`
      : t('session.feedback_failed')
  }

  async function handleRun() {
    if (!sessionId || !currentTaskId || !currentTask) return
    setFeedback({ loading: true, text: t('session.running'), kind: 'run' })
    try {
      await saveDraft(sessionId, currentTaskId, code)
      const { job_id } = await runCode(sessionId, currentTaskId, code)
      const result = await pollUntilDone(job_id)
      setFeedback({
        loading: false,
        text: formatJobResult(result, 'run'),
        kind: 'run',
      })
      // Refresh session for attempts/locked state
      const s = await getSession(sessionId)
      setSession(s)
      const updatedTask = s.tasks.find((t) => t.id === currentTaskId)
      if (updatedTask) {
        setCode(updatedTask.draft_code || code)
      }
    } catch (err: unknown) {
      setFeedback({
        loading: false,
        text:
          err &&
          typeof err === 'object' &&
          'response' in err &&
          (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
            ? String(
                (err as { response?: { data?: { detail?: string } } }).response?.data
                  ?.detail,
              )
            : t('error.generic'),
        kind: 'run',
      })
    }
  }

  async function handleSubmit() {
    if (!sessionId || !currentTaskId) return
    setFeedback({ loading: true, text: t('session.submitting'), kind: 'submit' })
    try {
      await saveDraft(sessionId, currentTaskId, code)
      const { job_id } = await submitCode(sessionId, currentTaskId, code)
      const result = await pollUntilDone(job_id)
      setFeedback({
        loading: false,
        text: formatJobResult(result, 'submit'),
        kind: 'submit',
      })
      // Refresh session for attempts/locked state
      const s = await getSession(sessionId)
      setSession(s)
      const updatedTask = s.tasks.find((task) => task.id === currentTaskId)
      if (updatedTask) {
        setCode(updatedTask.draft_code || code)
      }
      // If session is terminated, redirect
      if (s.status === 'terminated') {
        navigate(`/sessions/${sessionId}/result`)
        return
      }
      // Auto-finish if all tasks are locked (fully passed) or have no attempts left
      const allDone = s.tasks.every(
        (task) => task.locked || (task.attempts_left !== null && task.attempts_left <= 0),
      )
      if (allDone && s.tasks.length > 0) {
        try {
          await finishSession(sessionId)
          navigate(`/sessions/${sessionId}/result`)
        } catch {
          // silent — session might already be finished
        }
      }
    } catch (err: unknown) {
      setFeedback({
        loading: false,
        text:
          err &&
          typeof err === 'object' &&
          'response' in err &&
          (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
            ? String(
                (err as { response?: { data?: { detail?: string } } }).response?.data
                  ?.detail,
              )
            : t('error.generic'),
        kind: 'submit',
      })
    }
  }

  async function handleOverlayClick() {
    try {
      await document.documentElement.requestFullscreen()
      setOverlayVisible(false)
      // Report re-entry to server via a focus event
      if (sessionId) {
        sendEvents(sessionId, []).catch(() => undefined)
      }
    } catch {
      // ignore
    }
  }

  if (terminated) {
    return null // redirect handled above
  }

  if (!session) {
    return (
      <div style={{ padding: '2rem', fontFamily: 'sans-serif' }}>{t('app.loading')}</div>
    )
  }

  const paused = session.paused

  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        height: '100vh',
        fontFamily: 'sans-serif',
        overflow: 'hidden',
      }}
    >
      {/* Overlay for fullscreen/focus loss */}
      <Overlay visible={overlayVisible && !paused} onClick={handleOverlayClick} />

      {/* Paused overlay */}
      {paused && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0,0,0,0.8)',
            zIndex: 9998,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <div
            style={{
              color: '#fff',
              fontSize: '1.8rem',
              textAlign: 'center',
              padding: '2rem',
            }}
          >
            {t('session.paused')}
          </div>
        </div>
      )}

      {/* Top bar */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '0.5rem 1rem',
          background: '#1a1a2e',
          color: '#fff',
          flexShrink: 0,
        }}
      >
        <span style={{ fontWeight: 600 }}>{t('app.title')}</span>
        <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
          {lastSavedLabel && (
            <span style={{ fontSize: '0.8rem', color: '#aaa' }}>{lastSavedLabel}</span>
          )}
          {secondsLeft !== null && (
            <span
              style={{
                fontFamily: 'monospace',
                fontSize: '1.1rem',
                color: secondsLeft < 300 ? '#ff6b6b' : '#7ee8a2',
              }}
            >
              {t('assessment.timer', { time: formatTime(secondsLeft) })}
            </span>
          )}
        </div>
      </div>

      {/* Main content */}
      <div style={{ display: 'flex', flex: 1, overflow: 'hidden' }}>
        {/* Left panel - task list */}
        <div
          style={{
            width: '200px',
            flexShrink: 0,
            background: '#16213e',
            color: '#fff',
            overflowY: 'auto',
            padding: '1rem 0',
          }}
        >
          <div
            style={{
              padding: '0.5rem 1rem',
              fontSize: '0.8rem',
              textTransform: 'uppercase',
              color: '#aaa',
              letterSpacing: '0.05em',
            }}
          >
            {t('session.task_list')}
          </div>
          {session.tasks.map((task) => (
            <button
              key={task.id}
              onClick={() => handleSelectTask(task)}
              style={{
                display: 'block',
                width: '100%',
                textAlign: 'left',
                padding: '0.6rem 1rem',
                background: task.id === currentTaskId ? '#0f3460' : 'transparent',
                color: task.locked ? '#7ee8a2' : '#fff',
                border: 'none',
                cursor: 'pointer',
                fontSize: '0.9rem',
                borderLeft:
                  task.id === currentTaskId ? '3px solid #1a73e8' : '3px solid transparent',
              }}
            >
              {task.title}
              {task.locked && (
                <span
                  style={{
                    display: 'block',
                    fontSize: '0.7rem',
                    color: '#7ee8a2',
                    marginTop: '0.2rem',
                  }}
                >
                  {t('session.task_locked')}
                </span>
              )}
            </button>
          ))}
        </div>

        {/* Main panel */}
        <div
          style={{
            flex: 1,
            display: 'flex',
            flexDirection: 'column',
            overflow: 'hidden',
            background: '#1e1e1e',
          }}
        >
          {currentTask ? (
            <>
              {/* Statement */}
              <div
                style={{
                  padding: '1rem 1.5rem',
                  borderBottom: '1px solid #333',
                  background: '#252526',
                  color: '#d4d4d4',
                  maxHeight: '200px',
                  overflowY: 'auto',
                  flexShrink: 0,
                }}
              >
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'flex-start',
                    marginBottom: '0.5rem',
                  }}
                >
                  <strong style={{ fontSize: '1rem' }}>{currentTask.title}</strong>
                  <div style={{ display: 'flex', gap: '1rem', alignItems: 'center' }}>
                    {currentTask.attempts_left !== null && (
                      <span style={{ fontSize: '0.85rem', color: '#aaa' }}>
                        {t('assessment.attempts_left', {
                          count: currentTask.attempts_left,
                        })}
                      </span>
                    )}
                  </div>
                </div>
                <pre
                  style={{
                    margin: 0,
                    whiteSpace: 'pre-wrap',
                    fontFamily: 'sans-serif',
                    fontSize: '0.9rem',
                    color: '#ccc',
                  }}
                >
                  {currentTask.statement}
                </pre>

                {/* Visible tests for algorithm tasks */}
                {currentTask.type === 'algorithm' &&
                  currentTask.visible_tests.length > 0 && (
                    <div style={{ marginTop: '0.75rem' }}>
                      <strong style={{ fontSize: '0.85rem', color: '#9cdcfe' }}>
                        Example tests:
                      </strong>
                      <div style={{ marginTop: '0.4rem', display: 'flex', flexDirection: 'column', gap: '0.3rem' }}>
                        {currentTask.visible_tests.map((vt, i) => (
                          <div
                            key={i}
                            style={{
                              fontFamily: 'monospace',
                              fontSize: '0.8rem',
                              color: '#ccc',
                              background: '#1e1e1e',
                              padding: '0.3rem 0.6rem',
                              borderRadius: '3px',
                            }}
                          >
                            {`${currentTask.function_name}(${JSON.stringify(vt.args).slice(1, -1)}) → ${JSON.stringify(vt.expected)}`}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
              </div>

              {/* Editor area */}
              <div style={{ flex: 1, overflow: 'hidden', position: 'relative' }}>
                {currentTask.locked ? (
                  <div
                    style={{
                      position: 'absolute',
                      inset: 0,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      background: '#1e1e1e',
                      color: '#7ee8a2',
                      fontSize: '1.2rem',
                    }}
                  >
                    {t('session.task_locked')}
                  </div>
                ) : (
                  <CodeMirror
                    value={code}
                    height="100%"
                    extensions={[
                      python(),
                      EditorView.lineWrapping,
                      EditorView.domEventHandlers({
                        paste(event) {
                          event.preventDefault()
                          return true
                        },
                        drop(event) {
                          event.preventDefault()
                          return true
                        },
                      }),
                    ]}
                    theme={oneDark}
                    onChange={(val, viewUpdate: ViewUpdate) => {
                      setCode(val)
                      // Detect big_insert: over 40 chars inserted in one change
                      if (viewUpdate.docChanged && sessionId && currentTaskIdRef.current) {
                        let insertedLen = 0
                        viewUpdate.changes.iterChanges((_fA, _tA, _fB, _tB, inserted) => {
                          insertedLen += inserted.length
                        })
                        if (insertedLen > 40) {
                          sendEvents(sessionId, [
                            {
                              type: 'big_insert',
                              client_ts: new Date().toISOString(),
                              details: { chars: insertedLen },
                            },
                          ]).catch(() => undefined)
                        }
                      }
                    }}
                    style={{ height: '100%', fontSize: '14px' }}
                  />
                )}
              </div>

              {/* Action bar */}
              {!currentTask.locked && (
                <div
                  style={{
                    padding: '0.75rem 1rem',
                    background: '#252526',
                    borderTop: '1px solid #333',
                    display: 'flex',
                    gap: '0.75rem',
                    alignItems: 'center',
                    flexShrink: 0,
                  }}
                >
                  {currentTask.type === 'algorithm' && (
                    <button
                      onClick={handleRun}
                      disabled={feedback.loading}
                      style={{
                        padding: '0.5rem 1.2rem',
                        background: '#16a085',
                        color: '#fff',
                        border: 'none',
                        borderRadius: '4px',
                        cursor: feedback.loading ? 'wait' : 'pointer',
                        opacity: feedback.loading ? 0.6 : 1,
                      }}
                    >
                      {t('assessment.run')}
                    </button>
                  )}
                  <button
                    onClick={handleSubmit}
                    disabled={
                      feedback.loading ||
                      (currentTask.attempts_left !== null && currentTask.attempts_left <= 0)
                    }
                    style={{
                      padding: '0.5rem 1.2rem',
                      background: '#1a73e8',
                      color: '#fff',
                      border: 'none',
                      borderRadius: '4px',
                      cursor: feedback.loading ? 'wait' : 'pointer',
                      opacity:
                        feedback.loading ||
                        (currentTask.attempts_left !== null &&
                          currentTask.attempts_left <= 0)
                          ? 0.6
                          : 1,
                    }}
                  >
                    {t('assessment.submit')}
                  </button>
                </div>
              )}

              {/* Feedback panel */}
              {(feedback.text || feedback.loading) && (
                <div
                  style={{
                    padding: '0.75rem 1rem',
                    background: '#252526',
                    borderTop: '1px solid #444',
                    color: '#d4d4d4',
                    fontFamily: 'monospace',
                    fontSize: '0.9rem',
                    maxHeight: '150px',
                    overflowY: 'auto',
                    flexShrink: 0,
                    whiteSpace: 'pre-wrap',
                  }}
                >
                  <strong style={{ color: '#9cdcfe' }}>
                    {t('session.feedback_title')}:{' '}
                  </strong>
                  {feedback.text}
                </div>
              )}
            </>
          ) : (
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                height: '100%',
                color: '#666',
              }}
            >
              {t('app.loading')}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
