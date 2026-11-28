import { useState, useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { getTasks, importTasks } from '../../api/staff'
import type { TaskOut } from '../../api/staff'
import { useStaffAuth } from '../../hooks/useStaffAuth'
import StaffNav from '../../components/StaffNav'

export default function TaskBank() {
  const { t } = useTranslation()
  const { auth } = useStaffAuth()
  const [tasks, setTasks] = useState<TaskOut[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [importMsg, setImportMsg] = useState('')
  const fileRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    getTasks()
      .then(setTasks)
      .catch(() => setError(t('error.generic')))
      .finally(() => setLoading(false))
  }, [t])

  async function handleImport(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file) return
    setImportMsg('')
    try {
      const result = await importTasks(file)
      setImportMsg(t('staff.tasks.import_success', { count: result.imported }))
      if (result.errors?.length) {
        setImportMsg(
          t('staff.tasks.import_success', { count: result.imported }) +
            ' ' +
            t('staff.tasks.import_errors', { errors: result.errors.join(', ') }),
        )
      }
      const updated = await getTasks()
      setTasks(updated)
    } catch (err: unknown) {
      const msg =
        err &&
        typeof err === 'object' &&
        'response' in err &&
        (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
          ? String((err as { response: { data: { detail: string } } }).response.data.detail)
          : t('error.generic')
      setImportMsg(t('staff.tasks.import_failed') + ': ' + msg)
    }
    if (fileRef.current) fileRef.current.value = ''
  }

  if (!auth) return null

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
          <h2 style={{ margin: 0 }}>{t('staff.tasks.title')}</h2>
          <div style={{ display: 'flex', gap: '0.75rem' }}>
            <label
              style={{
                padding: '0.5rem 1rem',
                background: '#fff',
                border: '1px solid #1a73e8',
                borderRadius: '4px',
                color: '#1a73e8',
                cursor: 'pointer',
                fontSize: '0.9rem',
              }}
            >
              {t('staff.tasks.import_json')}
              <input
                type="file"
                accept=".json"
                ref={fileRef}
                onChange={handleImport}
                style={{ display: 'none' }}
              />
            </label>
            <Link
              to="/staff/tasks/new"
              style={{
                padding: '0.5rem 1rem',
                background: '#1a73e8',
                color: '#fff',
                borderRadius: '4px',
                textDecoration: 'none',
                fontSize: '0.9rem',
              }}
            >
              {t('staff.tasks.new')}
            </Link>
          </div>
        </div>

        {importMsg && (
          <div
            style={{
              padding: '0.75rem',
              borderRadius: '4px',
              marginBottom: '1rem',
              background: importMsg.includes(t('staff.tasks.import_failed'))
                ? '#fee'
                : '#efe',
              border: `1px solid ${importMsg.includes(t('staff.tasks.import_failed')) ? '#fcc' : '#cfc'}`,
              color: importMsg.includes(t('staff.tasks.import_failed')) ? '#c00' : '#060',
            }}
          >
            {importMsg}
          </div>
        )}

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
        ) : tasks.length === 0 ? (
          <p style={{ color: '#666' }}>{t('staff.tasks.empty')}</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', background: '#fff' }}>
            <thead>
              <tr style={{ background: '#f0f0f0' }}>
                <th style={thStyle}>{t('staff.tasks.col_title')}</th>
                <th style={thStyle}>{t('staff.tasks.col_type')}</th>
                <th style={thStyle}>{t('staff.tasks.col_author')}</th>
                <th style={thStyle}></th>
              </tr>
            </thead>
            <tbody>
              {tasks.map((task) => (
                <tr key={task.id} style={{ borderBottom: '1px solid #eee' }}>
                  <td style={tdStyle}>{task.title}</td>
                  <td style={tdStyle}>{task.type}</td>
                  <td style={tdStyle}>{task.author_name ?? '—'}</td>
                  <td style={tdStyle}>
                    <Link
                      to={`/staff/tasks/${task.id}`}
                      style={{ color: '#1a73e8', textDecoration: 'none', fontSize: '0.85rem' }}
                    >
                      {t('staff.edit')}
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
