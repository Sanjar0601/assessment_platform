import { useState, useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { getGroups, createGroup, importStudentsCsv } from '../../../api/staff'
import type { GroupOut } from '../../../api/staff'
import { useStaffAuth } from '../../../hooks/useStaffAuth'
import StaffNav from '../../../components/StaffNav'

export default function GroupsAdmin() {
  const { t } = useTranslation()
  const { auth } = useStaffAuth()
  const [groups, setGroups] = useState<GroupOut[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [newCode, setNewCode] = useState('')
  const [saving, setSaving] = useState(false)
  const csvRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    getGroups()
      .then(setGroups)
      .catch(() => setError(t('error.generic')))
      .finally(() => setLoading(false))
  }, [t])

  async function handleCreateGroup(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      const created = await createGroup(newCode)
      setGroups([...groups, created])
      setNewCode('')
      setMsg(t('staff.groups.created'))
      setTimeout(() => setMsg(''), 3000)
    } catch (err: unknown) {
      const detail =
        err &&
        typeof err === 'object' &&
        'response' in err &&
        (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
          ? String((err as { response: { data: { detail: string } } }).response.data.detail)
          : t('error.generic')
      setError(detail)
    } finally {
      setSaving(false)
    }
  }

  async function handleImportCsv(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file) return
    setError('')
    setMsg('')
    try {
      const result = await importStudentsCsv(file)
      setMsg(t('staff.groups.imported', { count: result.imported }))
      if (result.errors?.length) {
        setMsg(t('staff.groups.imported', { count: result.imported }) + ' ' + t('staff.tasks.import_errors', { errors: result.errors.join(', ') }))
      }
    } catch (err: unknown) {
      const detail =
        err &&
        typeof err === 'object' &&
        'response' in err &&
        (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
          ? String((err as { response: { data: { detail: string } } }).response.data.detail)
          : t('error.generic')
      setError(detail)
    }
    if (csvRef.current) csvRef.current.value = ''
  }

  if (!auth) return null

  return (
    <div style={{ fontFamily: 'sans-serif', minHeight: '100vh', background: '#f5f5f5' }}>
      <StaffNav role={auth.role} fullName={auth.full_name} />
      <div style={{ padding: '1.5rem', maxWidth: '700px', margin: '0 auto' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
          <h2 style={{ margin: 0 }}>{t('staff.groups.title')}</h2>
          <label
            style={{ padding: '0.5rem 1rem', background: '#fff', border: '1px solid #1a73e8', borderRadius: '4px', color: '#1a73e8', cursor: 'pointer', fontSize: '0.9rem' }}
          >
            {t('staff.groups.import_csv')}
            <input type="file" accept=".csv" ref={csvRef} onChange={handleImportCsv} style={{ display: 'none' }} />
          </label>
        </div>

        {error && <div style={errStyle}>{error}</div>}
        {msg && <div style={{ padding: '0.75rem', background: '#efe', border: '1px solid #cfc', borderRadius: '4px', color: '#060', marginBottom: '1rem' }}>{msg}</div>}

        <form onSubmit={handleCreateGroup} style={{ background: '#fff', padding: '1rem', borderRadius: '8px', marginBottom: '1.5rem', display: 'flex', gap: '0.75rem', alignItems: 'flex-end' }}>
          <div style={{ flex: 1 }}>
            <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: 500, fontSize: '0.9rem' }}>
              {t('staff.groups.new_code')}
            </label>
            <input
              value={newCode}
              onChange={(e) => setNewCode(e.target.value)}
              required
              placeholder="e.g. DT-23-01"
              style={{ width: '100%', padding: '0.5rem', border: '1px solid #ccc', borderRadius: '4px', fontSize: '0.9rem', boxSizing: 'border-box' }}
            />
          </div>
          <button
            type="submit"
            disabled={saving}
            style={{ padding: '0.5rem 1rem', background: '#1a73e8', color: '#fff', border: 'none', borderRadius: '4px', cursor: 'pointer', fontSize: '0.9rem', whiteSpace: 'nowrap' }}
          >
            {saving ? t('app.loading') : t('staff.groups.add')}
          </button>
        </form>

        {loading ? (
          <p>{t('app.loading')}</p>
        ) : groups.length === 0 ? (
          <p style={{ color: '#666' }}>{t('staff.groups.empty')}</p>
        ) : (
          <div style={{ background: '#fff', borderRadius: '8px', overflow: 'hidden' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ background: '#f0f0f0' }}>
                  <th style={thStyle}>{t('staff.groups.col_code')}</th>
                  <th style={thStyle}>{t('staff.groups.col_id')}</th>
                </tr>
              </thead>
              <tbody>
                {groups.map((g) => (
                  <tr key={g.id} style={{ borderBottom: '1px solid #eee' }}>
                    <td style={tdStyle}>{g.code}</td>
                    <td style={{ ...tdStyle, color: '#888', fontSize: '0.8rem' }}>{g.id}</td>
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

const thStyle: React.CSSProperties = { padding: '0.6rem 0.75rem', textAlign: 'left', fontWeight: 600, fontSize: '0.85rem', borderBottom: '2px solid #ddd' }
const tdStyle: React.CSSProperties = { padding: '0.6rem 0.75rem', fontSize: '0.85rem' }
const errStyle: React.CSSProperties = { padding: '0.75rem', background: '#fee', border: '1px solid #fcc', borderRadius: '4px', color: '#c00', marginBottom: '1rem' }
