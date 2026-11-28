import { useState, useEffect, useMemo } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { getResults, getResultsXlsxUrl, createRetake } from '../../api/staff'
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
  const [selectedGroup, setSelectedGroup] = useState<string>('')
  const [selectedStatus, setSelectedStatus] = useState<string>('')
  const [selectedFlag, setSelectedFlag] = useState<string>('')

  const groups = useMemo(() => {
    if (!results) return []
    const unique = [...new Set(results.students.map(s => s.group))].sort()
    return unique
  }, [results])

  const statuses = useMemo(() => {
    if (!results) return []
    return [...new Set(results.students.map(s => s.status))].sort()
  }, [results])

  const filteredStudents = useMemo(() => {
    if (!results) return []
    let list = results.students
    if (selectedGroup) list = list.filter(s => s.group === selectedGroup)
    if (selectedStatus) list = list.filter(s => s.status === selectedStatus)
    if (selectedFlag === 'retake') list = list.filter(s => s.is_retake)
    if (selectedFlag === 'terminated') list = list.filter(s => s.is_terminated)
    if (selectedFlag === 'none') list = list.filter(s => !s.is_retake && !s.is_terminated)
    return list
  }, [results, selectedGroup, selectedStatus, selectedFlag])

  useEffect(() => {
    if (!id) return
    getResults(id)
      .then(setResults)
      .catch(() => setError(t('error.generic')))
      .finally(() => setLoading(false))
  }, [id, t])

  async function handleRetake(studentId: string, name: string) {
    if (!id) return
    if (!confirm(t('staff.results.confirm_retake', { name }))) return
    try {
      await createRetake(id, [studentId])
      const updated = await getResults(id)
      setResults(updated)
    } catch {
      setError(t('error.generic'))
    }
  }

  if (!auth) return null

  return (
    <div style={{ fontFamily: 'sans-serif', minHeight: '100vh', background: '#f5f5f5' }}>
      <StaffNav role={auth.role} fullName={auth.full_name} />
      <div style={{ padding: '1.5rem', maxWidth: '1100px', margin: '0 auto' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
          <h2 style={{ margin: 0 }}>{t('staff.results.title')}</h2>
          <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center', flexWrap: 'wrap' }}>
            {groups.length > 1 && (
              <select
                value={selectedGroup}
                onChange={e => setSelectedGroup(e.target.value)}
                style={filterSelectStyle}
              >
                <option value="">{t('staff.results.all_groups')}</option>
                {groups.map(g => (
                  <option key={g} value={g}>{g}</option>
                ))}
              </select>
            )}
            {statuses.length > 1 && (
              <select
                value={selectedStatus}
                onChange={e => setSelectedStatus(e.target.value)}
                style={filterSelectStyle}
              >
                <option value="">{t('staff.results.all_statuses')}</option>
                {statuses.map(s => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            )}
            <select
              value={selectedFlag}
              onChange={e => setSelectedFlag(e.target.value)}
              style={filterSelectStyle}
            >
              <option value="">{t('staff.results.all_flags')}</option>
              <option value="retake">{t('staff.results.flag_retake')}</option>
              <option value="terminated">{t('staff.results.flag_terminated')}</option>
              <option value="none">{t('staff.results.flag_none')}</option>
            </select>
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
        ) : results && filteredStudents.length > 0 ? (
          <div style={{ background: '#fff', borderRadius: '8px', overflow: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: '600px' }}>
              <thead>
                <tr style={{ background: '#f0f0f0' }}>
                  <th style={thStyle}>#</th>
                  <th style={thStyle}>{t('staff.results.col_student')}</th>
                  <th style={thStyle}>{t('staff.results.col_group')}</th>
                  {results.task_titles.map((title, i) => (
                    <th key={i} style={{ ...thStyle, textAlign: 'center' }}>{title}</th>
                  ))}
                  <th style={{ ...thStyle, textAlign: 'center' }}>{t('staff.results.col_final')}</th>
                  <th style={thStyle}>{t('staff.results.col_status')}</th>
                  <th style={thStyle}>{t('staff.results.col_flags')}</th>
                  <th style={thStyle}></th>
                </tr>
              </thead>
              <tbody>
                {(() => {
                  const totalCols = 5 + results.task_titles.length
                  let rowNum = 0
                  let lastGroup = ''
                  const rows: React.ReactNode[] = []

                  for (const student of filteredStudents) {
                    if (!selectedGroup && student.group !== lastGroup) {
                      lastGroup = student.group
                      rowNum = 0
                      rows.push(
                        <tr key={`group-${student.group}`} style={{ background: '#e8eaf6' }}>
                          <td colSpan={totalCols} style={{ padding: '0.5rem 0.75rem', fontWeight: 700, fontSize: '0.9rem', color: '#333', borderBottom: '2px solid #c5cae9' }}>
                            {student.group}
                          </td>
                        </tr>
                      )
                    }
                    rowNum++

                    const rowBg =
                      student.is_terminated
                        ? '#ffecec'
                        : student.is_retake
                          ? '#fffbec'
                          : rowNum % 2 === 1
                            ? '#fff'
                            : '#fafafa'

                    const flags: string[] = []
                    if (student.is_retake) flags.push(t('staff.results.flag_retake'))
                    if (student.is_terminated) flags.push(t('staff.results.flag_terminated'))

                    rows.push(
                      <tr key={student.session_id} style={{ borderBottom: '1px solid #eee', background: rowBg }}>
                        <td style={{ ...tdStyle, color: '#888', width: '30px' }}>{rowNum}</td>
                        <td style={{ ...tdStyle, fontWeight: 500 }}>{student.full_name}</td>
                        <td style={{ ...tdStyle, color: '#666' }}>{student.group}</td>
                        {student.tasks.map((task) => {
                          const score = task.score
                          let color = '#333'
                          if (score !== null) {
                            if (score >= 80) color = '#1a7a1a'
                            else if (score >= 60) color = '#b87a00'
                            else if (score > 0) color = '#c00'
                            else color = '#999'
                          }
                          return (
                            <td key={task.task_id} style={{ ...tdStyle, textAlign: 'center', color, fontWeight: score !== null ? 600 : 400 }}>
                              {score !== null ? score.toFixed(1) : '—'}
                            </td>
                          )
                        })}
                        <td style={{
                          ...tdStyle,
                          textAlign: 'center',
                          fontWeight: 700,
                          fontSize: '0.95rem',
                          color: student.final_score !== null && student.final_score >= 60 ? '#1a7a1a' : '#c00',
                        }}>
                          {student.final_score !== null ? student.final_score.toFixed(1) : '—'}
                        </td>
                        <td style={tdStyle}>
                          <span style={{
                            padding: '0.15rem 0.5rem',
                            borderRadius: '10px',
                            fontSize: '0.75rem',
                            fontWeight: 500,
                            background: statusBg(student.status),
                            color: statusColor(student.status),
                          }}>
                            {student.status}
                          </span>
                        </td>
                        <td style={tdStyle}>
                          {flags.length > 0 ? flags.join(', ') : '—'}
                        </td>
                        <td style={tdStyle}>
                          <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center' }}>
                            <Link
                              to={`/staff/sessions/${student.session_id}/detail`}
                              style={{ color: '#1a73e8', textDecoration: 'none', fontSize: '0.8rem' }}
                            >
                              {t('staff.results.detail')}
                            </Link>
                            {!student.is_retake && student.status !== 'active' && (
                              <button
                                onClick={() => handleRetake(student.student_id, student.full_name)}
                                style={{ padding: '0.2rem 0.5rem', background: '#b87a00', color: '#fff', border: 'none', borderRadius: '4px', cursor: 'pointer', fontSize: '0.75rem' }}
                              >
                                {t('staff.results.retake')}
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    )
                  }
                  return rows
                })()}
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

function statusBg(s: string): string {
  switch (s) {
    case 'active': return '#e8f5e9'
    case 'finished': return '#e3f2fd'
    case 'terminated': return '#ffebee'
    case 'expired': return '#fff3e0'
    default: return '#f5f5f5'
  }
}

function statusColor(s: string): string {
  switch (s) {
    case 'active': return '#2e7d32'
    case 'finished': return '#1565c0'
    case 'terminated': return '#c62828'
    case 'expired': return '#e65100'
    default: return '#333'
  }
}

const thStyle: React.CSSProperties = {
  padding: '0.6rem 0.75rem',
  textAlign: 'left',
  fontWeight: 600,
  fontSize: '0.85rem',
  borderBottom: '2px solid #ddd',
  whiteSpace: 'nowrap',
}

const tdStyle: React.CSSProperties = {
  padding: '0.6rem 0.75rem',
  fontSize: '0.85rem',
}

const filterSelectStyle: React.CSSProperties = {
  padding: '0.4rem 0.6rem',
  borderRadius: '4px',
  border: '1px solid #ccc',
  fontSize: '0.9rem',
}

const errStyle: React.CSSProperties = {
  padding: '0.75rem',
  background: '#fee',
  border: '1px solid #fcc',
  borderRadius: '4px',
  color: '#c00',
  marginBottom: '1rem',
}
