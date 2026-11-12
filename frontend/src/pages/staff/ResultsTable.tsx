import { useState, useEffect } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { getResults, getResultsXlsxUrl } from '../../api/staff'
import type { AssessmentResults } from '../../api/staff'
import { useStaffAuth } from '../../hooks/useStaffAuth'
import StaffNav from '../../components/StaffNav'

export default function ResultsTable() {
  const { t } = useTranslation()
  const { auth } = useStaffAuth()
  const { id } = useParams<{ id: string }>()
  const [results, setResults] = useState<AssessmentResults | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!id) return
    getResults(id)
      .then(setResults)
      .catch(() => setError(t('error.generic')))
      .finally(() => setLoading(false))
  }, [id, t])

  if (!auth) return null

  return (
    <div style={{ fontFamily: 'sans-serif', minHeight: '100vh', background: '#f5f5f5' }}>
      <StaffNav role={auth.role} />
      <div style={{ padding: '1.5rem', maxWidth: '1100px', margin: '0 auto' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
          <h2 style={{ margin: 0 }}>{t('staff.results.title')}</h2>
          <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center' }}>
            {id && (
              <a
                href={getResultsXlsxUrl(id)}
                download
                style={{ padding: '0.5rem 1rem', background: '#1a7a1a', color: '#fff', borderRadius: '4px', textDecoration: 'none', fontSize: '0.9rem' }}
              >
                {t('staff.results.export_excel')}
              </a>
            )}
            <Link to={`/staff/assessments/${id}`} style={{ color: '#1a73e8', textDecoration: 'none', fontSize: '0.9rem' }}>
              &larr; {t('staff.back')}
            </Link>
          </div>
        </div>

        {error && <div style={errStyle}>{error}</div>}

        {loading ? (
          <p>{t('app.loading')}</p>
        ) : results && results.students.length > 0 ? (
          <div style={{ background: '#fff', borderRadius: '8px', overflow: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: '600px' }}>
              <thead>
                <tr style={{ background: '#f0f0f0' }}>
                  <th style={thStyle}>{t('staff.results.col_student')}</th>
                  {results.tasks.map((task) => (
                    <th key={task.slot_id} style={thStyle}>{task.title}</th>
                  ))}
                  <th style={thStyle}>{t('staff.results.col_final')}</th>
                  <th style={thStyle}>{t('staff.results.col_flags')}</th>
                  <th style={thStyle}></th>
                </tr>
              </thead>
              <tbody>
                {results.students.map((student) => {
                  const rowBg =
                    student.status === 'terminated'
                      ? '#ffecec'
                      : student.flags.includes('retake')
                        ? '#fffbec'
                        : '#fff'
                  return (
                    <tr key={student.session_id} style={{ borderBottom: '1px solid #eee', background: rowBg }}>
                      <td style={tdStyle}>{student.student_name}</td>
                      {results.tasks.map((task) => (
                        <td key={task.slot_id} style={{ ...tdStyle, textAlign: 'right' }}>
                          {student.scores[task.slot_id] != null
                            ? Number(student.scores[task.slot_id]).toFixed(1)
                            : '—'}
                        </td>
                      ))}
                      <td style={{ ...tdStyle, textAlign: 'right', fontWeight: 600 }}>
                        {student.final_score != null ? Number(student.final_score).toFixed(1) : '—'}
                      </td>
                      <td style={tdStyle}>
                        {student.flags.length > 0 ? student.flags.join(', ') : '—'}
                      </td>
                      <td style={tdStyle}>
                        <Link
                          to={`/staff/sessions/${student.session_id}/detail`}
                          style={{ color: '#1a73e8', textDecoration: 'none', fontSize: '0.8rem' }}
                        >
                          {t('staff.results.detail')}
                        </Link>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        ) : (
          !loading && <p style={{ color: '#666' }}>{t('staff.results.empty')}</p>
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
