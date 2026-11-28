import { useState, useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import {
  getStaffUsers,
  createStaffUser,
  updateStaffUser,
  deleteStaffUser,
} from '../../../api/staff'
import type { StaffUser } from '../../../api/staff'
import { useStaffAuth } from '../../../hooks/useStaffAuth'
import StaffNav from '../../../components/StaffNav'

interface FormState {
  email: string
  password: string
  full_name: string
  role: 'admin' | 'teacher'
}

const emptyForm: FormState = { email: '', password: '', full_name: '', role: 'teacher' }

export default function StaffAdmin() {
  const { t } = useTranslation()
  const { auth } = useStaffAuth()
  const [users, setUsers] = useState<StaffUser[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState<StaffUser | null>(null)
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState<FormState>(emptyForm)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    getStaffUsers()
      .then(setUsers)
      .catch(() => setError(t('error.generic')))
      .finally(() => setLoading(false))
  }, [t])

  function openCreate() {
    setEditing(null)
    setForm(emptyForm)
    setShowForm(true)
  }

  function openEdit(user: StaffUser) {
    setEditing(user)
    setForm({ email: user.email, password: '', full_name: user.full_name, role: user.role })
    setShowForm(true)
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      if (editing) {
        const updated = await updateStaffUser(editing.id, {
          email: form.email,
          full_name: form.full_name,
          role: form.role,
        })
        setUsers(users.map((u) => (u.id === editing.id ? updated : u)))
      } else {
        const created = await createStaffUser(form)
        setUsers([...users, created])
      }
      setShowForm(false)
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

  async function handleDelete(user: StaffUser) {
    if (!confirm(t('staff.admin.confirm_delete', { name: user.full_name }))) return
    try {
      await deleteStaffUser(user.id)
      setUsers(users.filter((u) => u.id !== user.id))
    } catch {
      setError(t('error.generic'))
    }
  }

  if (!auth) return null

  return (
    <div style={{ fontFamily: 'sans-serif', minHeight: '100vh', background: '#f5f5f5' }}>
      <StaffNav role={auth.role} fullName={auth.full_name} />
      <div style={{ padding: '1.5rem', maxWidth: '800px', margin: '0 auto' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
          <h2 style={{ margin: 0 }}>{t('staff.admin.staff_title')}</h2>
          <button
            onClick={openCreate}
            style={{ padding: '0.5rem 1rem', background: '#1a73e8', color: '#fff', border: 'none', borderRadius: '4px', cursor: 'pointer', fontSize: '0.9rem' }}
          >
            {t('staff.admin.add_staff')}
          </button>
        </div>

        {error && <div style={errStyle}>{error}</div>}

        {showForm && (
          <div style={{ background: '#fff', padding: '1.5rem', borderRadius: '8px', marginBottom: '1.5rem' }}>
            <h3 style={{ margin: '0 0 1rem', fontSize: '1rem' }}>
              {editing ? t('staff.admin.edit_staff') : t('staff.admin.add_staff')}
            </h3>
            <form onSubmit={handleSave}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem', marginBottom: '1rem' }}>
                <Field label={t('staff.login.email')}>
                  <input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required style={inputStyle} />
                </Field>
                {!editing && (
                  <Field label={t('staff.login.password')}>
                    <input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required={!editing} style={inputStyle} />
                  </Field>
                )}
                <Field label={t('staff.admin.full_name')}>
                  <input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required style={inputStyle} />
                </Field>
                <Field label={t('staff.admin.role')}>
                  <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as 'admin' | 'teacher' })} style={inputStyle}>
                    <option value="teacher">{t('staff.admin.role_teacher')}</option>
                    <option value="admin">{t('staff.admin.role_admin')}</option>
                  </select>
                </Field>
              </div>
              <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end' }}>
                <button type="button" onClick={() => setShowForm(false)} style={cancelBtnStyle}>
                  {t('staff.cancel')}
                </button>
                <button type="submit" disabled={saving} style={saveBtnStyle}>
                  {saving ? t('app.loading') : t('staff.save')}
                </button>
              </div>
            </form>
          </div>
        )}

        {loading ? (
          <p>{t('app.loading')}</p>
        ) : (
          <div style={{ background: '#fff', borderRadius: '8px', overflow: 'hidden' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ background: '#f0f0f0' }}>
                  <th style={thStyle}>{t('staff.admin.full_name')}</th>
                  <th style={thStyle}>{t('staff.login.email')}</th>
                  <th style={thStyle}>{t('staff.admin.role')}</th>
                  <th style={thStyle}></th>
                </tr>
              </thead>
              <tbody>
                {users.length === 0 ? (
                  <tr>
                    <td colSpan={4} style={{ padding: '1rem', textAlign: 'center', color: '#666' }}>
                      {t('staff.admin.no_staff')}
                    </td>
                  </tr>
                ) : (
                  users.map((user) => (
                    <tr key={user.id} style={{ borderBottom: '1px solid #eee' }}>
                      <td style={tdStyle}>{user.full_name}</td>
                      <td style={tdStyle}>{user.email}</td>
                      <td style={tdStyle}>{user.role}</td>
                      <td style={tdStyle}>
                        <button onClick={() => openEdit(user)} style={rowEditBtn}>
                          {t('staff.edit')}
                        </button>
                        <button onClick={() => handleDelete(user)} style={rowDeleteBtn}>
                          {t('staff.delete')}
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: 500, fontSize: '0.9rem' }}>
        {label}
      </label>
      {children}
    </div>
  )
}

const inputStyle: React.CSSProperties = { width: '100%', padding: '0.5rem', border: '1px solid #ccc', borderRadius: '4px', fontSize: '0.9rem', boxSizing: 'border-box' }
const thStyle: React.CSSProperties = { padding: '0.6rem 0.75rem', textAlign: 'left', fontWeight: 600, fontSize: '0.85rem', borderBottom: '2px solid #ddd' }
const tdStyle: React.CSSProperties = { padding: '0.6rem 0.75rem', fontSize: '0.85rem' }
const errStyle: React.CSSProperties = { padding: '0.75rem', background: '#fee', border: '1px solid #fcc', borderRadius: '4px', color: '#c00', marginBottom: '1rem' }
const cancelBtnStyle: React.CSSProperties = { padding: '0.6rem 1.2rem', border: '1px solid #ccc', borderRadius: '4px', background: '#fff', cursor: 'pointer' }
const saveBtnStyle: React.CSSProperties = { padding: '0.6rem 1.2rem', border: 'none', borderRadius: '4px', background: '#1a73e8', color: '#fff', cursor: 'pointer' }
const rowEditBtn: React.CSSProperties = { padding: '0.25rem 0.6rem', background: '#fff', border: '1px solid #1a73e8', borderRadius: '4px', color: '#1a73e8', cursor: 'pointer', fontSize: '0.8rem', marginRight: '0.5rem' }
const rowDeleteBtn: React.CSSProperties = { padding: '0.25rem 0.6rem', background: '#fee', border: '1px solid #fcc', borderRadius: '4px', color: '#c00', cursor: 'pointer', fontSize: '0.8rem' }
