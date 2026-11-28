import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { getAssessments } from '../../api/staff'
import type { AssessmentOut } from '../../api/staff'
import { useStaffAuth } from '../../hooks/useStaffAuth'
import StaffNav from '../../components/StaffNav'

export default function AssessmentList() {
  const { t } = useTranslation()
  const { auth } = useStaffAuth()
  const [assessments, setAssessments] = useState<AssessmentOut[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    getAssessments()
      .then(setAssessments)
      .catch(() => setError(t('error.generic')))
      .finally(() => setLoading(false))
  }, [t])

  if (!auth) return null

  const statusColor: Record<string, string> = {
    draft: '#888',
    open: '#1a7a1a',
    paused: '#b87a00',
    closed: '#c00',
  }

  return (
    <div style={{ fontFamily: 'sans-serif', minHeight: '100vh', background: '#f5f5f5' }}>
      <StaffNav role={auth.role} fullName={auth.full_name} />
      <div style={{ padding: '1.5rem', maxWidth: '900px', margin: '0 auto' }}>
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            marginBottom: '1rem',
          }}
        >
          <h2 style={{ margin: 0 }}>{t('staff.assessments.title')}</h2>
          <Link
            to="/staff/assessments/new"
            style={{
              padding: '0.5rem 1rem',
              background: '#1a73e8',
              color: '#fff',
              borderRadius: '4px',
              textDecoration: 'none',
              fontSize: '0.9rem',
            }}
          >
            {t('staff.assessments.new')}
          </Link>
        </div>

        {error && (
          <div
            style={{
              padding: '0.75rem',
              background: '#fee',
              border: '1px solid #fcc',
              borderRadius: '4px',
              color: '#c00',
              marginBottom: '1rem',
            }}
          >
            {error}
          </div>
        )}

        {loading ? (
          <p>{t('app.loading')}</p>
        ) : assessments.length === 0 ? (
          <p style={{ color: '#666' }}>{t('staff.assessments.empty')}</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', background: '#fff' }}>
            <thead>
              <tr style={{ background: '#f0f0f0' }}>
                <th style={thStyle}>{t('staff.assessments.col_title')}</th>
                <th style={thStyle}>{t('staff.assessments.col_kind')}</th>
                <th style={thStyle}>{t('staff.assessments.col_course')}</th>
                <th style={thStyle}>{t('staff.assessments.col_status')}</th>
                <th style={thStyle}></th>
              </tr>
            </thead>
            <tbody>
              {assessments.map((a) => (
                <tr key={a.id} style={{ borderBottom: '1px solid #eee' }}>
                  <td style={tdStyle}>{a.title}</td>
                  <td style={tdStyle}>{a.kind}</td>
                  <td style={tdStyle}>{a.course_name ?? a.course_id}</td>
                  <td style={tdStyle}>
                    <span style={{ color: statusColor[a.status] ?? '#333', fontWeight: 500 }}>
                      {a.status}
                    </span>
                  </td>
                  <td style={tdStyle}>
                    <Link
                      to={`/staff/assessments/${a.id}`}
                      style={{ color: '#1a73e8', textDecoration: 'none', fontSize: '0.85rem', marginRight: '0.75rem' }}
                    >
                      {t('staff.edit')}
                    </Link>
                    <Link
                      to={`/staff/assessments/${a.id}/live`}
                      style={{ color: '#1a73e8', textDecoration: 'none', fontSize: '0.85rem', marginRight: '0.75rem' }}
                    >
                      {t('staff.assessments.live')}
                    </Link>
                    <Link
                      to={`/staff/assessments/${a.id}/results`}
                      style={{ color: '#1a73e8', textDecoration: 'none', fontSize: '0.85rem' }}
                    >
                      {t('staff.assessments.results')}
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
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
  fontSize: '0.9rem',
}
