import { useState, useEffect } from 'react'
import { useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { getSessionDetail } from '../../api/staff'
import type { SessionDetail as SessionDetailType } from '../../api/staff'
import { useStaffAuth } from '../../hooks/useStaffAuth'
import StaffNav from '../../components/StaffNav'

export default function SessionDetail() {
  const { t } = useTranslation()
  const { auth } = useStaffAuth()
  const { id } = useParams<{ id: string }>()
  const [detail, setDetail] = useState<SessionDetailType | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [openTask, setOpenTask] = useState<string | null>(null)

  useEffect(() => {
    if (!id) return
    getSessionDetail(id)
      .then(setDetail)
      .catch(() => setError(t('error.generic')))
      .finally(() => setLoading(false))
  }, [id, t])

  if (!auth) return null

  return (
    <div style={{ fontFamily: 'sans-serif', minHeight: '100vh', background: '#f5f5f5' }}>
      <StaffNav role={auth.role} fullName={auth.full_name} />
      <div style={{ padding: '1.5rem', maxWidth: '1000px', margin: '0 auto' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
          <h2 style={{ margin: 0 }}>
            {t('staff.session_detail.title')}
            {detail && <span style={{ fontWeight: 400, fontSize: '1rem', marginLeft: '0.5rem', color: '#555' }}>— {detail.student_name}</span>}
          </h2>
          <button
            onClick={() => window.history.back()}
            style={{ background: 'none', border: 'none', color: '#1a73e8', cursor: 'pointer', fontSize: '0.9rem' }}
          >
            &larr; {t('staff.back')}
          </button>
        </div>

        {error && <div style={errStyle}>{error}</div>}

        {loading ? (
          <p>{t('app.loading')}</p>
        ) : detail ? (
          <>
            {/* Submissions */}
            <div style={{ background: '#fff', padding: '1rem', borderRadius: '8px', marginBottom: '1.5rem' }}>
              <h3 style={{ margin: '0 0 1rem', fontSize: '1rem' }}>{t('staff.session_detail.submissions')}</h3>
              {detail.tasks.map((taskDetail) => (
                <div key={taskDetail.session_task_id} style={{ marginBottom: '1rem', border: '1px solid #eee', borderRadius: '6px' }}>
                  <button
                    onClick={() =>
                      setOpenTask(openTask === taskDetail.session_task_id ? null : taskDetail.session_task_id)
                    }
                    style={{
                      width: '100%',
                      textAlign: 'left',
                      padding: '0.75rem',
                      background: '#f9f9f9',
                      border: 'none',
                      borderRadius: '6px',
                      cursor: 'pointer',
                      fontWeight: 600,
                      fontSize: '0.9rem',
                    }}
                  >
                    {taskDetail.title} ({taskDetail.submissions.length} {t('staff.session_detail.submissions_count')}) {openTask === taskDetail.session_task_id ? '▲' : '▼'}
                  </button>
                  {openTask === taskDetail.session_task_id && (
                    <div style={{ padding: '0.75rem' }}>
                      {taskDetail.submissions.length === 0 ? (
                        <p style={{ color: '#666', margin: 0 }}>{t('staff.session_detail.no_submissions')}</p>
                      ) : (
                        taskDetail.submissions.map((sub, idx) => (
                          <div key={sub.id} style={{ marginBottom: '1rem', border: '1px solid #eee', borderRadius: '4px', padding: '0.75rem' }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.5rem' }}>
                              <span style={{ fontSize: '0.85rem', fontWeight: 500 }}>
                                #{idx + 1} — {sub.kind} — {sub.status}
                                {sub.passed != null && sub.total != null && (
                                  <span style={{ marginLeft: '0.5rem', color: sub.passed === sub.total ? '#1a7a1a' : '#c00' }}>
                                    {sub.passed}/{sub.total}
                                  </span>
                                )}
                              </span>
                              <span style={{ fontSize: '0.8rem', color: '#888' }}>
                                {new Date(sub.created_at).toLocaleString()}
                              </span>
                            </div>
                            <pre
                              style={{
                                background: '#f4f4f4',
                                padding: '0.75rem',
                                borderRadius: '4px',
                                fontSize: '0.8rem',
                                overflowX: 'auto',
                                margin: 0,
                                fontFamily: 'monospace',
                                maxHeight: '300px',
                                overflowY: 'auto',
                              }}
                            >
                              {sub.code}
                            </pre>
                            {sub.feedback && Object.keys(sub.feedback).length > 0 && (
                              <pre
                                style={{
                                  background: '#fffbec',
                                  padding: '0.5rem',
                                  borderRadius: '4px',
                                  fontSize: '0.8rem',
                                  margin: '0.5rem 0 0',
                                  overflowX: 'auto',
                                }}
                              >
                                {JSON.stringify(sub.feedback, null, 2)}
                              </pre>
                            )}
                          </div>
                        ))
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>

            {/* Event timeline */}
            <div style={{ background: '#fff', padding: '1rem', borderRadius: '8px' }}>
              <h3 style={{ margin: '0 0 1rem', fontSize: '1rem' }}>{t('staff.session_detail.timeline')}</h3>
              {detail.events.length === 0 ? (
                <p style={{ color: '#666' }}>{t('staff.session_detail.no_events')}</p>
              ) : (
                <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                  <thead>
                    <tr style={{ background: '#f0f0f0' }}>
                      <th style={thStyle}>{t('staff.session_detail.col_time')}</th>
                      <th style={thStyle}>{t('staff.session_detail.col_type')}</th>
                      <th style={thStyle}>{t('staff.session_detail.col_incident')}</th>
                      <th style={thStyle}>{t('staff.session_detail.col_strike')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.events.map((ev) => (
                      <tr key={ev.id} style={{ borderBottom: '1px solid #eee', background: ev.is_strike ? '#ffecec' : '#fff' }}>
                        <td style={tdStyle}>{new Date(ev.server_ts).toLocaleString()}</td>
                        <td style={tdStyle}>{ev.type}</td>
                        <td style={tdStyle}>{ev.incident_no ?? '—'}</td>
                        <td style={tdStyle}>
                          {ev.is_strike ? (
                            <span style={{ color: '#c00', fontWeight: 600 }}>✓</span>
                          ) : (
                            '—'
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </>
        ) : null}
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
