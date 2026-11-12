import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { getAvailableAssessments } from '../api/student'
import LanguageSwitcher from '../components/LanguageSwitcher'
import type { AssessmentAvailable } from '../types'

function formatDateTime(dt: string | null): string {
  if (!dt) return '-'
  return new Date(dt).toLocaleString()
}

export default function AssessmentList() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [assessments, setAssessments] = useState<AssessmentAvailable[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    getAvailableAssessments()
      .then(setAssessments)
      .catch((err: unknown) => {
        if (
          err &&
          typeof err === 'object' &&
          'response' in err &&
          (err as { response?: { status?: number } }).response?.status === 401
        ) {
          navigate('/login', { replace: true })
        } else {
          setError(t('error.generic'))
        }
      })
      .finally(() => setLoading(false))
  }, [t, navigate])

  function kindLabel(kind: string): string {
    if (kind === 'classwork') return t('assessment.kind_classwork')
    if (kind === 'quiz') return t('assessment.kind_quiz')
    if (kind === 'midterm') return t('assessment.kind_midterm')
    return kind
  }

  if (loading) {
    return (
      <div style={{ padding: '2rem', fontFamily: 'sans-serif' }}>
        {t('app.loading')}
      </div>
    )
  }

  return (
    <div style={{ minHeight: '100vh', fontFamily: 'sans-serif', background: '#f5f5f5' }}>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          padding: '1rem 2rem',
          background: '#fff',
          boxShadow: '0 1px 3px rgba(0,0,0,0.1)',
        }}
      >
        <h1 style={{ margin: 0, fontSize: '1.3rem' }}>{t('app.title')}</h1>
        <LanguageSwitcher />
      </div>

      <div style={{ padding: '2rem', maxWidth: '800px', margin: '0 auto' }}>
        <h2>{t('assessment.available')}</h2>

        {error && (
          <div style={{ color: '#c00', marginBottom: '1rem' }}>{error}</div>
        )}

        {assessments.length === 0 ? (
          <p>{t('assessment.no_assessments')}</p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            {assessments.map((a) => (
              <div
                key={a.id}
                style={{
                  background: '#fff',
                  border: '1px solid #e0e0e0',
                  borderRadius: '8px',
                  padding: '1.5rem',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                }}
              >
                <div>
                  <div style={{ fontWeight: 600, fontSize: '1.1rem' }}>{a.title}</div>
                  <div style={{ color: '#666', marginTop: '0.3rem', fontSize: '0.9rem' }}>
                    {kindLabel(a.kind)}
                    {a.timer_min !== null && (
                      <span style={{ marginLeft: '1rem' }}>
                        {t('assessment.timer_min', { min: a.timer_min })}
                      </span>
                    )}
                  </div>
                  <div style={{ color: '#888', marginTop: '0.2rem', fontSize: '0.85rem' }}>
                    {t('assessment.closes', { time: formatDateTime(a.closes_at) })}
                  </div>
                </div>
                <button
                  onClick={() => navigate(`/assessments/${a.id}/pre-start`)}
                  style={{
                    padding: '0.6rem 1.2rem',
                    background: '#1a73e8',
                    color: '#fff',
                    border: 'none',
                    borderRadius: '4px',
                    fontSize: '1rem',
                    cursor: 'pointer',
                  }}
                >
                  {t('assessment.start')}
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
