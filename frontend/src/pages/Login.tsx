import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { getGroups, getStudents, loginStudent } from '../api/student'
import { loginStaff } from '../api/staff'
import { clearStaffAuth } from '../hooks/useStaffAuth'
import LanguageSwitcher from '../components/LanguageSwitcher'
import type { Group, Student } from '../types'

type Tab = 'student' | 'admin'

export default function Login() {
  const { t } = useTranslation()
  const navigate = useNavigate()

  const [tab, setTab] = useState<Tab>('student')

  // Student state
  const [groups, setGroups] = useState<Group[]>([])
  const [students, setStudents] = useState<Student[]>([])
  const [selectedGroup, setSelectedGroup] = useState('')
  const [selectedStudent, setSelectedStudent] = useState('')

  // Staff state
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  // Shared state
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    getGroups()
      .then(setGroups)
      .catch(() => setError(t('error.generic')))
  }, [t])

  useEffect(() => {
    if (!selectedGroup) {
      setStudents([])
      setSelectedStudent('')
      return
    }
    getStudents(selectedGroup)
      .then((s) => {
        setStudents(s)
        setSelectedStudent('')
      })
      .catch(() => setError(t('error.generic')))
  }, [selectedGroup, t])

  function handleTabChange(newTab: Tab) {
    setTab(newTab)
    setError('')
  }

  async function handleStudentSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!selectedGroup || !selectedStudent) return
    setLoading(true)
    setError('')
    try {
      await loginStudent(selectedStudent, selectedGroup)
      navigate('/assessments')
    } catch (err: unknown) {
      if (
        err &&
        typeof err === 'object' &&
        'response' in err &&
        (err as { response?: { status?: number } }).response?.status === 409
      ) {
        setError('Active session already exists. Please contact your teacher.')
      } else {
        setError(t('error.generic'))
      }
    } finally {
      setLoading(false)
    }
  }

  async function handleStaffSubmit(e: React.FormEvent) {
    e.preventDefault()
    setLoading(true)
    setError('')
    clearStaffAuth()
    try {
      const res = await loginStaff(email, password)
      if (res.role === 'admin') {
        navigate('/staff/admin/staff')
      } else {
        navigate('/staff/tasks')
      }
    } catch {
      setError(t('staff.login.error'))
    } finally {
      setLoading(false)
    }
  }

  const tabStyle = (active: boolean): React.CSSProperties => ({
    flex: 1,
    padding: '0.75rem',
    border: 'none',
    borderBottom: active ? '2px solid #1a73e8' : '2px solid transparent',
    background: 'none',
    fontSize: '1rem',
    fontWeight: active ? 600 : 400,
    color: active ? '#1a73e8' : '#666',
    cursor: 'pointer',
  })

  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'flex',
        flexDirection: 'column',
        fontFamily: 'sans-serif',
        background: '#f5f5f5',
      }}
    >
      <div
        style={{
          display: 'flex',
          justifyContent: 'flex-end',
          padding: '1rem',
        }}
      >
        <LanguageSwitcher />
      </div>

      <div
        style={{
          flex: 1,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        <div
          style={{
            background: '#fff',
            borderRadius: '8px',
            boxShadow: '0 2px 8px rgba(0,0,0,0.1)',
            width: '360px',
            maxWidth: '100%',
            overflow: 'hidden',
          }}
        >
          {/* Tabs */}
          <div style={{ display: 'flex', borderBottom: '1px solid #eee' }}>
            <button
              type="button"
              style={tabStyle(tab === 'student')}
              onClick={() => handleTabChange('student')}
            >
              {t('login.tab_student')}
            </button>
            <button
              type="button"
              style={tabStyle(tab === 'admin')}
              onClick={() => handleTabChange('admin')}
            >
              {t('login.tab_admin')}
            </button>
          </div>

          <div style={{ padding: '2rem' }}>
            {error && (
              <div
                style={{
                  background: '#fee',
                  border: '1px solid #fcc',
                  borderRadius: '4px',
                  padding: '0.75rem',
                  marginBottom: '1rem',
                  color: '#c00',
                }}
              >
                {error}
              </div>
            )}

            {tab === 'student' ? (
              <form onSubmit={handleStudentSubmit}>
                <div style={{ marginBottom: '1rem' }}>
                  <label
                    style={{ display: 'block', marginBottom: '0.4rem', fontWeight: 500 }}
                  >
                    {t('login.group')}
                  </label>
                  <select
                    value={selectedGroup}
                    onChange={(e) => setSelectedGroup(e.target.value)}
                    style={{
                      width: '100%',
                      padding: '0.5rem',
                      border: '1px solid #ccc',
                      borderRadius: '4px',
                      fontSize: '1rem',
                    }}
                    required
                  >
                    <option value="">{t('login.group')}</option>
                    {groups.map((g) => (
                      <option key={g.id} value={g.id}>
                        {g.code}
                      </option>
                    ))}
                  </select>
                </div>

                <div style={{ marginBottom: '1.5rem' }}>
                  <label
                    style={{ display: 'block', marginBottom: '0.4rem', fontWeight: 500 }}
                  >
                    {t('login.name')}
                  </label>
                  <select
                    value={selectedStudent}
                    onChange={(e) => setSelectedStudent(e.target.value)}
                    disabled={!selectedGroup}
                    style={{
                      width: '100%',
                      padding: '0.5rem',
                      border: '1px solid #ccc',
                      borderRadius: '4px',
                      fontSize: '1rem',
                      background: !selectedGroup ? '#f9f9f9' : '#fff',
                    }}
                    required
                  >
                    <option value="">
                      {!selectedGroup
                        ? t('login.select_group_first')
                        : t('login.name')}
                    </option>
                    {students.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.full_name}
                      </option>
                    ))}
                  </select>
                </div>

                <button
                  type="submit"
                  disabled={loading || !selectedGroup || !selectedStudent}
                  style={{
                    width: '100%',
                    padding: '0.75rem',
                    background: '#1a73e8',
                    color: '#fff',
                    border: 'none',
                    borderRadius: '4px',
                    fontSize: '1rem',
                    cursor: loading ? 'wait' : 'pointer',
                    opacity: loading || !selectedGroup || !selectedStudent ? 0.7 : 1,
                  }}
                >
                  {loading ? t('login.logging_in') : t('login.submit')}
                </button>
              </form>
            ) : (
              <form onSubmit={handleStaffSubmit}>
                <div style={{ marginBottom: '1rem' }}>
                  <label
                    style={{ display: 'block', marginBottom: '0.4rem', fontWeight: 500 }}
                  >
                    {t('staff.login.email')}
                  </label>
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                    style={{
                      width: '100%',
                      padding: '0.5rem',
                      border: '1px solid #ccc',
                      borderRadius: '4px',
                      fontSize: '1rem',
                      boxSizing: 'border-box',
                    }}
                  />
                </div>
                <div style={{ marginBottom: '1.5rem' }}>
                  <label
                    style={{ display: 'block', marginBottom: '0.4rem', fontWeight: 500 }}
                  >
                    {t('staff.login.password')}
                  </label>
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                    style={{
                      width: '100%',
                      padding: '0.5rem',
                      border: '1px solid #ccc',
                      borderRadius: '4px',
                      fontSize: '1rem',
                      boxSizing: 'border-box',
                    }}
                  />
                </div>
                <button
                  type="submit"
                  disabled={loading}
                  style={{
                    width: '100%',
                    padding: '0.75rem',
                    background: '#1a73e8',
                    color: '#fff',
                    border: 'none',
                    borderRadius: '4px',
                    fontSize: '1rem',
                    cursor: loading ? 'wait' : 'pointer',
                    opacity: loading ? 0.7 : 1,
                  }}
                >
                  {loading ? t('app.loading') : t('staff.login.submit')}
                </button>
              </form>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
