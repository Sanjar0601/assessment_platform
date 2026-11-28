import { useState, useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import {
  getCourses,
  createCourse,
  getGroups,
  getCourseGroups,
  enrollGroup,
  unenrollGroup,
} from '../../../api/staff'
import type { CourseOut, GroupOut } from '../../../api/staff'
import { useStaffAuth } from '../../../hooks/useStaffAuth'
import StaffNav from '../../../components/StaffNav'

export default function CoursesAdmin() {
  const { t } = useTranslation()
  const { auth } = useStaffAuth()
  const [courses, setCourses] = useState<CourseOut[]>([])
  const [groups, setGroups] = useState<GroupOut[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [newName, setNewName] = useState('')
  const [saving, setSaving] = useState(false)
  const [expandedCourse, setExpandedCourse] = useState<string | null>(null)
  const [courseGroups, setCourseGroups] = useState<Record<string, GroupOut[]>>({})
  const [enrollSelect, setEnrollSelect] = useState<Record<string, string>>({})

  useEffect(() => {
    Promise.all([getCourses(), getGroups()])
      .then(([cs, gs]) => {
        setCourses(cs)
        setGroups(gs)
      })
      .catch(() => setError(t('error.generic')))
      .finally(() => setLoading(false))
  }, [t])

  async function handleExpand(courseId: string) {
    if (expandedCourse === courseId) {
      setExpandedCourse(null)
      return
    }
    setExpandedCourse(courseId)
    if (!courseGroups[courseId]) {
      try {
        const cg = await getCourseGroups(courseId)
        setCourseGroups({ ...courseGroups, [courseId]: cg })
      } catch {
        setError(t('error.generic'))
      }
    }
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      const created = await createCourse(newName)
      setCourses([...courses, created])
      setNewName('')
      setMsg(t('staff.courses.created'))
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

  async function handleEnroll(courseId: string) {
    const groupId = enrollSelect[courseId]
    if (!groupId) return
    try {
      await enrollGroup(courseId, groupId)
      const updated = await getCourseGroups(courseId)
      setCourseGroups({ ...courseGroups, [courseId]: updated })
      setEnrollSelect({ ...enrollSelect, [courseId]: '' })
    } catch {
      setError(t('error.generic'))
    }
  }

  async function handleUnenroll(courseId: string, groupId: string) {
    try {
      await unenrollGroup(courseId, groupId)
      const updated = (courseGroups[courseId] ?? []).filter((g) => g.id !== groupId)
      setCourseGroups({ ...courseGroups, [courseId]: updated })
    } catch {
      setError(t('error.generic'))
    }
  }

  if (!auth) return null

  return (
    <div style={{ fontFamily: 'sans-serif', minHeight: '100vh', background: '#f5f5f5' }}>
      <StaffNav role={auth.role} fullName={auth.full_name} />
      <div style={{ padding: '1.5rem', maxWidth: '800px', margin: '0 auto' }}>
        <h2 style={{ margin: '0 0 1rem' }}>{t('staff.courses.title')}</h2>

        {error && <div style={errStyle}>{error}</div>}
        {msg && <div style={{ padding: '0.75rem', background: '#efe', border: '1px solid #cfc', borderRadius: '4px', color: '#060', marginBottom: '1rem' }}>{msg}</div>}

        <form onSubmit={handleCreate} style={{ background: '#fff', padding: '1rem', borderRadius: '8px', marginBottom: '1.5rem', display: 'flex', gap: '0.75rem', alignItems: 'flex-end' }}>
          <div style={{ flex: 1 }}>
            <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: 500, fontSize: '0.9rem' }}>
              {t('staff.courses.new_name')}
            </label>
            <input
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              required
              placeholder={t('staff.courses.name_placeholder')}
              style={{ width: '100%', padding: '0.5rem', border: '1px solid #ccc', borderRadius: '4px', fontSize: '0.9rem', boxSizing: 'border-box' }}
            />
          </div>
          <button
            type="submit"
            disabled={saving}
            style={{ padding: '0.5rem 1rem', background: '#1a73e8', color: '#fff', border: 'none', borderRadius: '4px', cursor: 'pointer', fontSize: '0.9rem', whiteSpace: 'nowrap' }}
          >
            {saving ? t('app.loading') : t('staff.courses.add')}
          </button>
        </form>

        {loading ? (
          <p>{t('app.loading')}</p>
        ) : courses.length === 0 ? (
          <p style={{ color: '#666' }}>{t('staff.courses.empty')}</p>
        ) : (
          <div>
            {courses.map((course) => (
              <div key={course.id} style={{ background: '#fff', borderRadius: '8px', marginBottom: '0.75rem', overflow: 'hidden', border: '1px solid #eee' }}>
                <button
                  onClick={() => handleExpand(course.id)}
                  style={{ width: '100%', textAlign: 'left', padding: '0.75rem 1rem', background: '#f9f9f9', border: 'none', cursor: 'pointer', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}
                >
                  <span style={{ fontWeight: 600, fontSize: '0.95rem' }}>{course.name}</span>
                  <span style={{ color: '#888', fontSize: '0.85rem' }}>
                    {course.owner_name ?? ''}
                    {expandedCourse === course.id ? ' ▲' : ' ▼'}
                  </span>
                </button>

                {expandedCourse === course.id && (
                  <div style={{ padding: '1rem' }}>
                    <div style={{ marginBottom: '0.75rem' }}>
                      <strong style={{ fontSize: '0.9rem' }}>{t('staff.courses.enrolled_groups')}</strong>
                    </div>
                    {(courseGroups[course.id] ?? []).length === 0 ? (
                      <p style={{ color: '#888', fontSize: '0.85rem' }}>{t('staff.courses.no_groups')}</p>
                    ) : (
                      <div style={{ marginBottom: '0.75rem' }}>
                        {(courseGroups[course.id] ?? []).map((g) => (
                          <div key={g.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0.3rem 0', borderBottom: '1px solid #f0f0f0' }}>
                            <span style={{ fontSize: '0.85rem' }}>{g.code}</span>
                            <button
                              onClick={() => handleUnenroll(course.id, g.id)}
                              style={{ padding: '0.2rem 0.5rem', background: '#fee', border: '1px solid #fcc', borderRadius: '4px', cursor: 'pointer', color: '#c00', fontSize: '0.8rem' }}
                            >
                              {t('staff.remove')}
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                    <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                      <select
                        value={enrollSelect[course.id] ?? ''}
                        onChange={(e) => setEnrollSelect({ ...enrollSelect, [course.id]: e.target.value })}
                        style={{ padding: '0.4rem', border: '1px solid #ccc', borderRadius: '4px', fontSize: '0.85rem', flex: 1 }}
                      >
                        <option value="">{t('staff.courses.select_group')}</option>
                        {groups
                          .filter((g) => !(courseGroups[course.id] ?? []).find((cg) => cg.id === g.id))
                          .map((g) => (
                            <option key={g.id} value={g.id}>{g.code}</option>
                          ))}
                      </select>
                      <button
                        onClick={() => handleEnroll(course.id)}
                        disabled={!enrollSelect[course.id]}
                        style={{ padding: '0.4rem 0.9rem', background: enrollSelect[course.id] ? '#1a73e8' : '#ccc', color: '#fff', border: 'none', borderRadius: '4px', cursor: enrollSelect[course.id] ? 'pointer' : 'not-allowed', fontSize: '0.85rem' }}
                      >
                        {t('staff.courses.enroll')}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

const errStyle: React.CSSProperties = { padding: '0.75rem', background: '#fee', border: '1px solid #fcc', borderRadius: '4px', color: '#c00', marginBottom: '1rem' }
