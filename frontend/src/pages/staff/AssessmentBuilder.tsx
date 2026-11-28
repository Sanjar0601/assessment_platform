import { useState, useEffect } from 'react'
import { useNavigate, useParams, Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  getAssessment,
  createAssessment,
  updateAssessment,
  getSlots,
  addSlot,
  addVariant,
  removeVariant,
  getTasks,
  getCourses,
  openAssessment,
  pauseAssessment,
  resumeAssessment,
  closeAssessment,
  extendAssessment,
} from '../../api/staff'
import type { AssessmentOut, SlotOut, TaskOut, CourseOut, AssessmentIn } from '../../api/staff'
import { useStaffAuth } from '../../hooks/useStaffAuth'
import StaffNav from '../../components/StaffNav'

export default function AssessmentBuilder() {
  const { t } = useTranslation()
  const { auth } = useStaffAuth()
  const navigate = useNavigate()
  const { id } = useParams<{ id?: string }>()
  const isNew = !id || id === 'new'

  // Form state
  const [title, setTitle] = useState('')
  const [kind, setKind] = useState<'classwork' | 'quiz' | 'midterm'>('classwork')
  const [courseId, setCourseId] = useState('')
  const [timerMin, setTimerMin] = useState('')
  const [opensAt, setOpensAt] = useState('')
  const [closesAt, setClosesAt] = useState('')
  const [shuffle, setShuffle] = useState(false)
  const [strikeLimit, setStrikeLimit] = useState('3')

  const [assessment, setAssessment] = useState<AssessmentOut | null>(null)
  const [slots, setSlots] = useState<SlotOut[]>([])
  const [courses, setCourses] = useState<CourseOut[]>([])
  const [tasks, setTasks] = useState<TaskOut[]>([])
  const [taskSearch, setTaskSearch] = useState('')
  const [selectedSlotForAdd, setSelectedSlotForAdd] = useState<string | null>(null)

  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [extendMin, setExtendMin] = useState('10')

  useEffect(() => {
    getCourses().then(setCourses).catch(() => {})
    getTasks().then(setTasks).catch(() => {})
  }, [])

  useEffect(() => {
    if (isNew) return
    getAssessment(id!).then((a) => {
      setAssessment(a)
      setTitle(a.title)
      setKind(a.kind)
      setCourseId(a.course_id)
      setTimerMin(a.timer_min ? String(a.timer_min) : '')
      setOpensAt(a.opens_at ? a.opens_at.slice(0, 16) : '')
      setClosesAt(a.closes_at ? a.closes_at.slice(0, 16) : '')
      setShuffle(a.shuffle)
      setStrikeLimit(String(a.strike_limit))
    })
    getSlots(id!).then(setSlots).catch(() => {})
  }, [id, isNew])

  async function handleSave(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      const data: AssessmentIn = {
        title,
        kind,
        course_id: courseId,
        timer_min: timerMin ? parseInt(timerMin) : null,
        opens_at: opensAt ? new Date(opensAt).toISOString() : null,
        closes_at: closesAt ? new Date(closesAt).toISOString() : null,
        shuffle,
        strike_limit: parseInt(strikeLimit),
      }
      if (isNew) {
        const created = await createAssessment(data)
        navigate(`/staff/assessments/${created.id}`)
      } else {
        const updated = await updateAssessment(id!, data)
        setAssessment(updated)
        setMsg(t('staff.assessments.saved'))
        setTimeout(() => setMsg(''), 3000)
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
    } finally {
      setSaving(false)
    }
  }

  async function handleAddSlot() {
    if (!id) return
    try {
      const nextPos = slots.length > 0 ? Math.max(...slots.map((s) => s.position ?? 0)) + 1 : 1
      const slot = await addSlot(id, nextPos)
      setSlots([...slots, slot])
    } catch {
      setError(t('error.generic'))
    }
  }

  async function handleAddVariant(slotId: string, taskId: string) {
    if (!id) return
    try {
      const variant = await addVariant(id, slotId, taskId)
      setSlots(
        slots.map((s) =>
          s.id === slotId ? { ...s, variants: [...s.variants, variant] } : s,
        ),
      )
      setSelectedSlotForAdd(null)
      setTaskSearch('')
    } catch {
      setError(t('error.generic'))
    }
  }

  async function handleRemoveVariant(slotId: string, variantId: string) {
    if (!id) return
    try {
      await removeVariant(id, slotId, variantId)
      setSlots(
        slots.map((s) =>
          s.id === slotId
            ? { ...s, variants: s.variants.filter((v) => v.id !== variantId) }
            : s,
        ),
      )
    } catch {
      setError(t('error.generic'))
    }
  }

  async function handleAction(action: string) {
    if (!id) return
    try {
      if (action === 'open') await openAssessment(id)
      else if (action === 'pause') await pauseAssessment(id)
      else if (action === 'resume') await resumeAssessment(id)
      else if (action === 'close') await closeAssessment(id)
      else if (action === 'extend') await extendAssessment(id, parseInt(extendMin))
      const updated = await getAssessment(id)
      setAssessment(updated)
    } catch {
      setError(t('error.generic'))
    }
  }

  const filteredTasks = taskSearch
    ? tasks.filter((t) => t.title.toLowerCase().includes(taskSearch.toLowerCase()))
    : tasks

  if (!auth) return null

  return (
    <div style={{ fontFamily: 'sans-serif', minHeight: '100vh', background: '#f5f5f5' }}>
      <StaffNav role={auth.role} fullName={auth.full_name} />
      <div style={{ padding: '1.5rem', maxWidth: '900px', margin: '0 auto' }}>
        <h2 style={{ margin: '0 0 1.5rem' }}>
          {isNew ? t('staff.assessments.new') : t('staff.assessments.edit')}
        </h2>

        {error && (
          <div style={errStyle}>{error}</div>
        )}
        {msg && (
          <div style={{ padding: '0.75rem', background: '#efe', border: '1px solid #cfc', borderRadius: '4px', color: '#060', marginBottom: '1rem' }}>
            {msg}
          </div>
        )}

        <form onSubmit={handleSave} style={{ background: '#fff', padding: '1.5rem', borderRadius: '8px', marginBottom: '1.5rem' }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
            <Field label={t('staff.assessments.field_title')}>
              <input value={title} onChange={(e) => setTitle(e.target.value)} required style={inputStyle} />
            </Field>
            <Field label={t('staff.assessments.field_kind')}>
              <select value={kind} onChange={(e) => setKind(e.target.value as typeof kind)} style={inputStyle}>
                <option value="classwork">{t('assessment.kind_classwork')}</option>
                <option value="quiz">{t('assessment.kind_quiz')}</option>
                <option value="midterm">{t('assessment.kind_midterm')}</option>
              </select>
            </Field>
            <Field label={t('staff.assessments.field_course')}>
              <select value={courseId} onChange={(e) => setCourseId(e.target.value)} required style={inputStyle}>
                <option value="">{t('staff.assessments.select_course')}</option>
                {courses.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </Field>
            <Field label={t('staff.assessments.field_timer')}>
              <input type="number" min={1} value={timerMin} onChange={(e) => setTimerMin(e.target.value)} placeholder={t('staff.assessments.no_timer')} style={inputStyle} />
            </Field>
            <Field label={t('staff.assessments.field_opens')}>
              <input type="datetime-local" value={opensAt} onChange={(e) => setOpensAt(e.target.value)} style={inputStyle} />
            </Field>
            <Field label={t('staff.assessments.field_closes')}>
              <input type="datetime-local" value={closesAt} onChange={(e) => setClosesAt(e.target.value)} style={inputStyle} />
            </Field>
            <Field label={t('staff.assessments.field_strike_limit')}>
              <input type="number" min={1} value={strikeLimit} onChange={(e) => setStrikeLimit(e.target.value)} style={inputStyle} />
            </Field>
            <Field label={t('staff.assessments.field_shuffle')}>
              <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginTop: '0.3rem' }}>
                <input type="checkbox" checked={shuffle} onChange={(e) => setShuffle(e.target.checked)} />
                {t('staff.assessments.shuffle_on')}
              </label>
            </Field>
          </div>

          <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end', marginTop: '0.5rem' }}>
            <button type="button" onClick={() => navigate('/staff/assessments')} style={cancelBtnStyle}>
              {t('staff.cancel')}
            </button>
            <button type="submit" disabled={saving} style={saveBtnStyle}>
              {saving ? t('app.loading') : t('staff.save')}
            </button>
          </div>
        </form>

        {!isNew && assessment && (
          <>
            {/* Assessment actions */}
            <div style={{ background: '#fff', padding: '1rem', borderRadius: '8px', marginBottom: '1.5rem' }}>
              <h3 style={{ margin: '0 0 0.75rem', fontSize: '1rem' }}>{t('staff.assessments.actions')}</h3>
              <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
                {assessment.status === 'draft' && (
                  <button onClick={() => handleAction('open')} style={actionBtnStyle('#1a7a1a')}>
                    {t('staff.assessments.action_open')}
                  </button>
                )}
                {assessment.status === 'open' && (
                  <button onClick={() => handleAction('pause')} style={actionBtnStyle('#b87a00')}>
                    {t('staff.assessments.action_pause')}
                  </button>
                )}
                {assessment.status === 'paused' && (
                  <button onClick={() => handleAction('resume')} style={actionBtnStyle('#1a73e8')}>
                    {t('staff.assessments.action_resume')}
                  </button>
                )}
                {(assessment.status === 'open' || assessment.status === 'paused') && (
                  <>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                      <input
                        type="number"
                        min={1}
                        value={extendMin}
                        onChange={(e) => setExtendMin(e.target.value)}
                        style={{ width: '70px', padding: '0.4rem', border: '1px solid #ccc', borderRadius: '4px' }}
                      />
                      <button onClick={() => handleAction('extend')} style={actionBtnStyle('#555')}>
                        {t('staff.assessments.action_extend')}
                      </button>
                    </div>
                    <button onClick={() => handleAction('close')} style={actionBtnStyle('#c00')}>
                      {t('staff.assessments.action_close')}
                    </button>
                  </>
                )}
                <Link
                  to={`/staff/assessments/${id}/live`}
                  style={{ padding: '0.5rem 1rem', background: '#1a73e8', color: '#fff', borderRadius: '4px', textDecoration: 'none', fontSize: '0.9rem' }}
                >
                  {t('staff.assessments.live')}
                </Link>
                <Link
                  to={`/staff/assessments/${id}/results`}
                  style={{ padding: '0.5rem 1rem', background: '#555', color: '#fff', borderRadius: '4px', textDecoration: 'none', fontSize: '0.9rem' }}
                >
                  {t('staff.assessments.results')}
                </Link>
                <Link
                  to={`/staff/assessments/${id}/violations`}
                  style={{ padding: '0.5rem 1rem', background: '#888', color: '#fff', borderRadius: '4px', textDecoration: 'none', fontSize: '0.9rem' }}
                >
                  {t('staff.assessments.violations')}
                </Link>
              </div>
            </div>

            {/* Slots panel */}
            <div style={{ background: '#fff', padding: '1rem', borderRadius: '8px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem' }}>
                <h3 style={{ margin: 0, fontSize: '1rem' }}>{t('staff.assessments.slots')}</h3>
                <button onClick={handleAddSlot} style={{ padding: '0.4rem 0.8rem', background: '#fff', border: '1px solid #1a73e8', borderRadius: '4px', color: '#1a73e8', cursor: 'pointer', fontSize: '0.85rem' }}>
                  + {t('staff.assessments.add_slot')}
                </button>
              </div>

              {slots.length === 0 && (
                <p style={{ color: '#666', fontSize: '0.9rem' }}>{t('staff.assessments.no_slots')}</p>
              )}

              {slots.map((slot, idx) => (
                <div key={slot.id} style={{ border: '1px solid #eee', borderRadius: '6px', padding: '0.75rem', marginBottom: '0.75rem' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                    <strong style={{ fontSize: '0.9rem' }}>{t('staff.assessments.slot')} {idx + 1}</strong>
                    <button
                      onClick={() => setSelectedSlotForAdd(selectedSlotForAdd === slot.id ? null : slot.id)}
                      style={{ padding: '0.3rem 0.7rem', background: '#fff', border: '1px solid #1a73e8', borderRadius: '4px', color: '#1a73e8', cursor: 'pointer', fontSize: '0.8rem' }}
                    >
                      + {t('staff.assessments.add_variant')}
                    </button>
                  </div>

                  {slot.variants.length === 0 && (
                    <p style={{ color: '#888', fontSize: '0.85rem', margin: 0 }}>{t('staff.assessments.no_variants')}</p>
                  )}

                  {slot.variants.map((v) => (
                    <div key={v.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0.3rem 0', borderBottom: '1px solid #f0f0f0' }}>
                      <span style={{ fontSize: '0.85rem' }}>{v.task_title ?? v.snapshot_id}</span>
                      <button
                        onClick={() => handleRemoveVariant(slot.id, v.id)}
                        style={{ padding: '0.2rem 0.5rem', background: '#fee', border: '1px solid #fcc', borderRadius: '4px', cursor: 'pointer', color: '#c00', fontSize: '0.8rem' }}
                      >
                        {t('staff.remove')}
                      </button>
                    </div>
                  ))}

                  {selectedSlotForAdd === slot.id && (
                    <div style={{ marginTop: '0.75rem', padding: '0.75rem', background: '#f9f9f9', borderRadius: '4px' }}>
                      <input
                        type="text"
                        placeholder={t('staff.assessments.search_tasks')}
                        value={taskSearch}
                        onChange={(e) => setTaskSearch(e.target.value)}
                        style={{ width: '100%', padding: '0.4rem', border: '1px solid #ccc', borderRadius: '4px', fontSize: '0.85rem', boxSizing: 'border-box', marginBottom: '0.5rem' }}
                      />
                      <div style={{ maxHeight: '200px', overflowY: 'auto' }}>
                        {filteredTasks.map((task) => (
                          <div
                            key={task.id}
                            style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0.3rem 0', borderBottom: '1px solid #eee' }}
                          >
                            <span style={{ fontSize: '0.85rem' }}>
                              {task.title} <span style={{ color: '#888' }}>({task.type})</span>
                            </span>
                            <button
                              onClick={() => handleAddVariant(slot.id, task.id)}
                              style={{ padding: '0.2rem 0.5rem', background: '#1a73e8', border: 'none', borderRadius: '4px', cursor: 'pointer', color: '#fff', fontSize: '0.8rem' }}
                            >
                              {t('staff.add')}
                            </button>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </>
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

const inputStyle: React.CSSProperties = {
  width: '100%',
  padding: '0.5rem',
  border: '1px solid #ccc',
  borderRadius: '4px',
  fontSize: '0.9rem',
  boxSizing: 'border-box',
}

const errStyle: React.CSSProperties = {
  padding: '0.75rem',
  background: '#fee',
  border: '1px solid #fcc',
  borderRadius: '4px',
  color: '#c00',
  marginBottom: '1rem',
}

const cancelBtnStyle: React.CSSProperties = {
  padding: '0.6rem 1.2rem',
  border: '1px solid #ccc',
  borderRadius: '4px',
  background: '#fff',
  cursor: 'pointer',
}

const saveBtnStyle: React.CSSProperties = {
  padding: '0.6rem 1.2rem',
  border: 'none',
  borderRadius: '4px',
  background: '#1a73e8',
  color: '#fff',
  cursor: 'pointer',
}

function actionBtnStyle(bg: string): React.CSSProperties {
  return {
    padding: '0.5rem 1rem',
    background: bg,
    color: '#fff',
    border: 'none',
    borderRadius: '4px',
    cursor: 'pointer',
    fontSize: '0.9rem',
  }
}
