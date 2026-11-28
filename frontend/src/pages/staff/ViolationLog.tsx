import { useState, useEffect } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { getViolationLog } from '../../api/staff'
import type { ViolationRow } from '../../api/staff'
import { useStaffAuth } from '../../hooks/useStaffAuth'
import StaffNav from '../../components/StaffNav'

export default function ViolationLog() {
  const { t } = useTranslation()
  const { auth } = useStaffAuth()
  const { id } = useParams<{ id: string }>()
  const [violations, setViolations] = useState<ViolationRow[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [filterType, setFilterType] = useState('')

  useEffect(() => {
    if (!id) return
    getViolationLog(id)
      .then((data) => setViolations(data.violations))
      .catch(() => setError(t('error.generic')))
      .finally(() => setLoading(false))
  }, [id, t])

  const eventTypes = Array.from(new Set(violations.map((v) => v.event_type)))

  const filtered = filterType
    ? violations.filter((v) => v.event_type === filterType)
    : violations

  if (!auth) return null

  return (
    <div style={{ fontFamily: 'sans-serif', minHeight: '100vh', background: '#f5f5f5' }}>
      <StaffNav role={auth.role} fullName={auth.full_name} />
      <div style={{ padding: '1.5rem', maxWidth: '1000px', margin: '0 auto' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
          <h2 style={{ margin: 0 }}>{t('staff.violations.title')}</h2>
          <Link to={`/staff/assessments/${id}`} style={{ color: '#1a73e8', textDecoration: 'none', fontSize: '0.9rem' }}>
            &larr; {t('staff.back')}
          </Link>
        </div>

        {error && <div style={errStyle}>{error}</div>}

        <div style={{ marginBottom: '1rem' }}>
          <label style={{ marginRight: '0.5rem', fontSize: '0.9rem', fontWeight: 500 }}>
            {t('staff.violations.filter_type')}:
          </label>
          <select
            value={filterType}
            onChange={(e) => setFilterType(e.target.value)}
            style={{ padding: '0.4rem', border: '1px solid #ccc', borderRadius: '4px', fontSize: '0.9rem' }}
          >
            <option value="">{t('staff.violations.all_types')}</option>
            {eventTypes.map((et) => (
              <option key={et} value={et}>{et}</option>
            ))}
          </select>
        </div>

        {loading ? (
          <p>{t('app.loading')}</p>
        ) : filtered.length === 0 ? (
          <p style={{ color: '#666' }}>{t('staff.violations.empty')}</p>
        ) : (
          <div style={{ background: '#fff', borderRadius: '8px', overflow: 'hidden' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ background: '#f0f0f0' }}>
                  <th style={thStyle}>{t('staff.violations.col_student')}</th>
                  <th style={thStyle}>{t('staff.violations.col_type')}</th>
                  <th style={thStyle}>{t('staff.violations.col_time')}</th>
                  <th style={thStyle}>{t('staff.violations.col_incident')}</th>
                  <th style={thStyle}>{t('staff.violations.col_strike')}</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((v, idx) => (
                  <tr
                    key={idx}
                    style={{ borderBottom: '1px solid #eee', background: v.is_strike ? '#ffecec' : '#fff' }}
                  >
                    <td style={tdStyle}>{v.student_name}</td>
                    <td style={tdStyle}>{v.event_type}</td>
                    <td style={tdStyle}>{new Date(v.server_ts).toLocaleString()}</td>
                    <td style={tdStyle}>{v.incident_no ?? '—'}</td>
                    <td style={tdStyle}>
                      {v.is_strike ? (
                        <span style={{ color: '#c00', fontWeight: 600 }}>✓</span>
                      ) : (
                        '—'
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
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
