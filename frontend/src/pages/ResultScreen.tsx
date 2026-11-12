import { useState, useEffect } from 'react'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { getSessionResult } from '../api/student'
import type { SessionResultOut } from '../types'

function formatDateTime(dt: string): string {
  return new Date(dt).toLocaleString()
}

export default function ResultScreen() {
  const { t } = useTranslation()
  const { id: sessionId } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [result, setResult] = useState<SessionResultOut | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!sessionId) return
    getSessionResult(sessionId)
      .then(setResult)
      .catch((err: unknown) => {
        if (
          err &&
          typeof err === 'object' &&
          'response' in err &&
          (err as { response?: { status?: number } }).response?.status === 401
        ) {
          navigate('/login', { replace: true })
        } else if (
          err &&
          typeof err === 'object' &&
          'response' in err &&
          (err as { response?: { status?: number } }).response?.status === 403
        ) {
          setError('Results are not available yet.')
        } else {
          setError(t('error.generic'))
        }
      })
      .finally(() => setLoading(false))
  }, [sessionId, navigate, t])

  if (loading) {
    return (
      <div style={{ padding: '2rem', fontFamily: 'sans-serif' }}>{t('app.loading')}</div>
    )
  }

  if (error) {
    return (
      <div style={{ padding: '2rem', fontFamily: 'sans-serif' }}>
        <p style={{ color: '#c00' }}>{error}</p>
        <Link to="/assessments">{t('result.back_to_list')}</Link>
      </div>
    )
  }

  if (!result) return null

  const terminated = result.status === 'terminated'

  return (
    <div
      style={{
        minHeight: '100vh',
        fontFamily: 'sans-serif',
        background: '#f5f5f5',
        padding: '2rem',
      }}
    >
      <div style={{ maxWidth: '700px', margin: '0 auto' }}>
        <h1 style={{ marginTop: 0 }}>
          {terminated ? t('result.terminated_title') : t('result.title')}
        </h1>

        {terminated && result.incidents && result.incidents.length > 0 && (
          <div
            style={{
              background: '#fff3cd',
              border: '1px solid #ffc107',
              borderRadius: '8px',
              padding: '1.5rem',
              marginBottom: '2rem',
            }}
          >
            <p style={{ margin: '0 0 1rem 0', color: '#856404' }}>
              {t('result.terminated_desc')}
            </p>
            <h3 style={{ margin: '0 0 0.75rem 0' }}>{t('result.incidents')}</h3>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.9rem' }}>
              <thead>
                <tr>
                  <th
                    style={{
                      textAlign: 'left',
                      padding: '0.5rem',
                      borderBottom: '2px solid #ffc107',
                    }}
                  >
                    {t('result.incident_time')}
                  </th>
                  <th
                    style={{
                      textAlign: 'left',
                      padding: '0.5rem',
                      borderBottom: '2px solid #ffc107',
                    }}
                  >
                    {t('result.incident_type')}
                  </th>
                </tr>
              </thead>
              <tbody>
                {result.incidents.map((inc) => (
                  <tr key={inc.incident_no}>
                    <td style={{ padding: '0.5rem', borderBottom: '1px solid #ffe69c' }}>
                      {formatDateTime(inc.server_ts)}
                    </td>
                    <td style={{ padding: '0.5rem', borderBottom: '1px solid #ffe69c' }}>
                      {inc.type}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {!terminated && (
          <div
            style={{
              background: '#fff',
              border: '1px solid #e0e0e0',
              borderRadius: '8px',
              padding: '1.5rem',
              marginBottom: '2rem',
            }}
          >
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr>
                  <th
                    style={{
                      textAlign: 'left',
                      padding: '0.75rem',
                      borderBottom: '2px solid #e0e0e0',
                    }}
                  >
                    {t('result.task')}
                  </th>
                  <th
                    style={{
                      textAlign: 'right',
                      padding: '0.75rem',
                      borderBottom: '2px solid #e0e0e0',
                    }}
                  >
                    {t('result.score')}
                  </th>
                  <th
                    style={{
                      textAlign: 'right',
                      padding: '0.75rem',
                      borderBottom: '2px solid #e0e0e0',
                    }}
                  >
                    {t('result.attempts')}
                  </th>
                </tr>
              </thead>
              <tbody>
                {result.tasks.map((task) => (
                  <tr key={task.task_id}>
                    <td style={{ padding: '0.75rem', borderBottom: '1px solid #f0f0f0' }}>
                      {task.title}
                    </td>
                    <td
                      style={{
                        padding: '0.75rem',
                        borderBottom: '1px solid #f0f0f0',
                        textAlign: 'right',
                      }}
                    >
                      {task.score !== null ? task.score.toFixed(1) : '-'}
                    </td>
                    <td
                      style={{
                        padding: '0.75rem',
                        borderBottom: '1px solid #f0f0f0',
                        textAlign: 'right',
                      }}
                    >
                      {task.attempts_used}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <td
                    style={{
                      padding: '0.75rem',
                      fontWeight: 600,
                      borderTop: '2px solid #e0e0e0',
                    }}
                  >
                    {t('result.final_score')}
                  </td>
                  <td
                    style={{
                      padding: '0.75rem',
                      fontWeight: 600,
                      textAlign: 'right',
                      borderTop: '2px solid #e0e0e0',
                    }}
                  >
                    {result.final_score !== null ? result.final_score.toFixed(1) : '-'}
                  </td>
                  <td style={{ borderTop: '2px solid #e0e0e0' }}></td>
                </tr>
              </tfoot>
            </table>

            {result.is_retake && (
              <p
                style={{
                  marginTop: '1rem',
                  color: '#856404',
                  background: '#fff3cd',
                  padding: '0.75rem',
                  borderRadius: '4px',
                  margin: '1rem 0 0 0',
                }}
              >
                {t('result.retake_cap')}
              </p>
            )}
          </div>
        )}

        <Link
          to="/assessments"
          style={{
            display: 'inline-block',
            padding: '0.6rem 1.2rem',
            background: '#1a73e8',
            color: '#fff',
            textDecoration: 'none',
            borderRadius: '4px',
          }}
        >
          {t('result.back_to_list')}
        </Link>
      </div>
    </div>
  )
}
