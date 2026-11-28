import { useState, useEffect, useCallback } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  getLiveBoard,
  pauseAssessment,
  resumeAssessment,
  closeAssessment,
  extendAssessment,
  restoreSession,
  terminateSession,
  releaseStudent,
} from '../../api/staff'
import type { LiveBoardData, LiveStudentRow } from '../../api/staff'
import { useStaffAuth } from '../../hooks/useStaffAuth'
import StaffNav from '../../components/StaffNav'
import RestoreDialog from '../../components/RestoreDialog'

export default function LiveBoard() {
  const { t } = useTranslation()
  const { auth } = useStaffAuth()
  const { id } = useParams<{ id: string }>()
  const [data, setData] = useState<LiveBoardData | null>(null)
  const [error, setError] = useState('')
  const [restoreTarget, setRestoreTarget] = useState<LiveStudentRow | null>(null)
  const [extendMin, setExtendMin] = useState('10')
  const [msg, setMsg] = useState('')

  const refresh = useCallback(async () => {
    if (!id) return
    try {
      const result = await getLiveBoard(id)
      setData(result)
      setError('')
    } catch {
      setError(t('error.generic'))
    }
  }, [id, t])

  useEffect(() => {
    refresh()
    const interval = setInterval(refresh, 5000)
    return () => clearInterval(interval)
  }, [refresh])

  async function handleAction(action: string) {
    if (!id) return
    try {
      if (action === 'pause') await pauseAssessment(id)
      else if (action === 'resume') await resumeAssessment(id)
      else if (action === 'close') await closeAssessment(id)
      else if (action === 'extend') await extendAssessment(id, parseInt(extendMin))
      await refresh()
      setMsg(t('staff.live.action_done'))
      setTimeout(() => setMsg(''), 3000)
    } catch {
      setError(t('error.generic'))
    }
  }

  async function handleRestore(reason: string, newTimerMin: number | null) {
    if (!restoreTarget) return
    try {
      await restoreSession(restoreTarget.session_id, reason, newTimerMin)
      setRestoreTarget(null)
      await refresh()
      setMsg(t('staff.live.restored'))
      setTimeout(() => setMsg(''), 3000)
    } catch {
      setError(t('error.generic'))
    }
  }

  async function handleTerminate(row: LiveStudentRow) {
    if (!confirm(t('staff.live.confirm_terminate', { name: row.full_name }))) return
    try {
      await terminateSession(row.session_id)
      await refresh()
    } catch {
      setError(t('error.generic'))
    }
  }

  async function handleRelease(row: LiveStudentRow) {
    try {
      await releaseStudent(row.student_id)
      await refresh()
    } catch {
      setError(t('error.generic'))
    }
  }

  if (!auth) return null

  const status = data?.status ?? ''

  return (
    <div style={{ fontFamily: 'sans-serif', minHeight: '100vh', background: '#f5f5f5' }}>
      <StaffNav role={auth.role} fullName={auth.full_name} />
      {restoreTarget && (
        <RestoreDialog
          onConfirm={handleRestore}
          onCancel={() => setRestoreTarget(null)}
        />
      )}
      <div style={{ padding: '1.5rem', maxWidth: '1100px', margin: '0 auto' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
          <h2 style={{ margin: 0 }}>{t('staff.live.title')}</h2>
          <Link to={`/staff/assessments/${id}`} style={{ color: '#1a73e8', textDecoration: 'none', fontSize: '0.9rem' }}>
            &larr; {t('staff.back')}
          </Link>
        </div>

        {error && <div style={errStyle}>{error}</div>}
        {msg && <div style={{ padding: '0.75rem', background: '#efe', border: '1px solid #cfc', borderRadius: '4px', color: '#060', marginBottom: '1rem' }}>{msg}</div>}

        {/* Class-level controls */}
        <div style={{ background: '#fff', padding: '1rem', borderRadius: '8px', marginBottom: '1rem', display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
          <strong style={{ fontSize: '0.9rem', marginRight: '0.5rem' }}>
            {t('staff.live.status')}: <span style={{ color: status === 'open' ? '#1a7a1a' : status === 'paused' ? '#b87a00' : '#888' }}>{status}</span>
          </strong>
          {status === 'open' && (
            <button onClick={() => handleAction('pause')} style={classBtnStyle('#b87a00')}>
              {t('staff.assessments.action_pause')}
            </button>
          )}
          {status === 'paused' && (
            <button onClick={() => handleAction('resume')} style={classBtnStyle('#1a73e8')}>
              {t('staff.assessments.action_resume')}
            </button>
          )}
          {(status === 'open' || status === 'paused') && (
            <>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                <input
                  type="number"
                  min={1}
                  value={extendMin}
                  onChange={(e) => setExtendMin(e.target.value)}
                  style={{ width: '70px', padding: '0.4rem', border: '1px solid #ccc', borderRadius: '4px' }}
                />
                <button onClick={() => handleAction('extend')} style={classBtnStyle('#555')}>
                  {t('staff.assessments.action_extend')}
                </button>
              </div>
              <button onClick={() => handleAction('close')} style={classBtnStyle('#c00')}>
                {t('staff.assessments.action_close')}
              </button>
            </>
          )}
        </div>

        {data ? (
          <div style={{ background: '#fff', borderRadius: '8px', overflow: 'hidden' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ background: '#f0f0f0' }}>
                  <th style={thStyle}>{t('staff.live.col_student')}</th>
                  <th style={thStyle}>{t('staff.live.col_status')}</th>
                  <th style={thStyle}>{t('staff.live.col_task')}</th>
                  <th style={thStyle}>{t('staff.live.col_strikes')}</th>
                  <th style={thStyle}>{t('staff.live.col_heartbeat')}</th>
                  <th style={thStyle}>{t('staff.live.col_flags')}</th>
                  <th style={thStyle}>{t('staff.live.col_actions')}</th>
                </tr>
              </thead>
              <tbody>
                {data.students.length === 0 ? (
                  <tr>
                    <td colSpan={7} style={{ padding: '1rem', textAlign: 'center', color: '#666' }}>
                      {t('staff.live.no_students')}
                    </td>
                  </tr>
                ) : (
                  data.students.map((row) => (
                    <tr key={row.session_id} style={{ borderBottom: '1px solid #eee' }}>
                      <td style={tdStyle}>{row.full_name}</td>
                      <td style={tdStyle}>
                        <span style={{ color: row.status === 'active' ? '#1a7a1a' : row.status === 'terminated' ? '#c00' : '#888' }}>
                          {row.status}
                        </span>
                      </td>
                      <td style={tdStyle}>{row.current_task ?? '—'}</td>
                      <td style={tdStyle}>{row.strikes}</td>
                      <td style={tdStyle}>
                        {row.last_heartbeat_at ? new Date(row.last_heartbeat_at).toLocaleTimeString() : '—'}
                      </td>
                      <td style={tdStyle}>
                        {row.flags.length > 0 ? row.flags.join(', ') : '—'}
                      </td>
                      <td style={tdStyle}>
                        <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                          <button
                            onClick={() => handleRelease(row)}
                            style={rowBtnStyle('#555')}
                          >
                            {t('staff.live.release')}
                          </button>
                          <button
                            onClick={() => setRestoreTarget(row)}
                            style={rowBtnStyle('#1a73e8')}
                          >
                            {t('staff.live.restore')}
                          </button>
                          <button
                            onClick={() => handleTerminate(row)}
                            style={rowBtnStyle('#c00')}
                          >
                            {t('staff.live.terminate')}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        ) : (
          <p>{t('app.loading')}</p>
        )}
      </div>
    </div>
  )
}

const thStyle: React.CSSProperties = {
  padding: '0.6rem 0.75rem',
  textAlign: 'left',
  fontWeight: 600,
  fontSize: '0.85rem',
  borderBottom: '2px solid #ddd',
}

const tdStyle: React.CSSProperties = {
  padding: '0.6rem 0.75rem',
  fontSize: '0.85rem',
}

const errStyle: React.CSSProperties = {
  padding: '0.75rem',
  background: '#fee',
  border: '1px solid #fcc',
  borderRadius: '4px',
  color: '#c00',
  marginBottom: '1rem',
}

function classBtnStyle(bg: string): React.CSSProperties {
  return { padding: '0.4rem 0.9rem', background: bg, color: '#fff', border: 'none', borderRadius: '4px', cursor: 'pointer', fontSize: '0.85rem' }
}

function rowBtnStyle(bg: string): React.CSSProperties {
  return { padding: '0.25rem 0.5rem', background: bg, color: '#fff', border: 'none', borderRadius: '4px', cursor: 'pointer', fontSize: '0.8rem' }
}
