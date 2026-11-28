import { useState, useEffect } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  getTask,
  getTaskTestCases,
  createTask,
  updateTask,
} from '../../api/staff'
import type { TaskIn, TestCaseIn, TestCaseOut, AstRule } from '../../api/staff'
import { useStaffAuth } from '../../hooks/useStaffAuth'
import StaffNav from '../../components/StaffNav'

interface TestRow {
  id?: string
  args: string
  expected: string
  visible: boolean
}

interface AstRuleRow {
  rule: string
  name: string
  value: string
}

export default function TaskForm() {
  const { t } = useTranslation()
  const { auth } = useStaffAuth()
  const navigate = useNavigate()
  const { id } = useParams<{ id?: string }>()
  const isNew = !id || id === 'new'

  const [title, setTitle] = useState('')
  const [type, setType] = useState<'algorithm' | 'theoretical'>('algorithm')
  const [statement, setStatement] = useState('')
  const [functionName, setFunctionName] = useState('')
  const [functionParams, setFunctionParams] = useState('')
  const [compareMode, setCompareMode] = useState<'exact' | 'unordered' | 'float'>('exact')
  const [attemptMode, setAttemptMode] = useState<'limited' | 'unlimited'>('limited')
  const [maxAttempts, setMaxAttempts] = useState('5')
  const [timeBest, setTimeBest] = useState('5')
  const [timeAvg, setTimeAvg] = useState('10')
  const [timeWorst, setTimeWorst] = useState('20')
  const [testTimeLimit, setTestTimeLimit] = useState('2')

  // Theoretical checks
  const [stdin, setStdin] = useState('')
  const [expectedStdout, setExpectedStdout] = useState('')
  const [astRules, setAstRules] = useState<AstRuleRow[]>([])

  // Algorithm tests
  const [tests, setTests] = useState<TestRow[]>([])

  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (isNew) return
    getTask(id).then((task) => {
      setTitle(task.title)
      setType(task.type)
      setStatement(task.statement)
      setFunctionName(task.function_name ?? '')
      setFunctionParams(task.function_params ?? '')
      setCompareMode(task.compare_mode ?? 'exact')
      setAttemptMode(task.attempt_mode)
      setMaxAttempts(String(task.max_attempts ?? 5))
      setTimeBest(String(task.time_best ?? 5))
      setTimeAvg(String(task.time_avg ?? 10))
      setTimeWorst(String(task.time_worst ?? 20))
      setTestTimeLimit(String(task.test_time_limit ?? 2))
      if (task.checks) {
        setStdin(task.checks.stdin ?? '')
        setExpectedStdout(task.checks.expected_stdout ?? '')
        setAstRules(
          (task.checks.ast ?? []).map((r: AstRule) => ({
            rule: r.rule,
            name: r.name ?? '',
            value: String(r.value ?? ''),
          })),
        )
      }
    })
    if (!isNew && id) {
      getTaskTestCases(id).then((tcs: TestCaseOut[]) => {
        setTests(
          tcs
            .sort((a, b) => a.position - b.position)
            .map((tc) => ({
              id: tc.id,
              args: JSON.stringify(tc.args),
              expected: JSON.stringify(tc.expected),
              visible: tc.visible,
            })),
        )
      })
    }
  }, [id, isNew])

  function addTestRow() {
    setTests([...tests, { args: '[]', expected: 'null', visible: false }])
  }

  function removeTestRow(idx: number) {
    setTests(tests.filter((_, i) => i !== idx))
  }

  function updateTest(idx: number, field: keyof TestRow, value: string | boolean) {
    setTests(tests.map((t, i) => (i === idx ? { ...t, [field]: value } : t)))
  }

  function addAstRule() {
    setAstRules([...astRules, { rule: 'defines_function', name: '', value: '' }])
  }

  function removeAstRule(idx: number) {
    setAstRules(astRules.filter((_, i) => i !== idx))
  }

  function updateAstRule(idx: number, field: keyof AstRuleRow, value: string) {
    setAstRules(astRules.map((r, i) => (i === idx ? { ...r, [field]: value } : r)))
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError('')

    try {
      let parsedTests: TestCaseIn[] = []
      if (type === 'algorithm') {
        parsedTests = tests.map((t, i) => {
          let args: unknown[] | null = null
          let expected: unknown = null
          try {
            args = JSON.parse(t.args)
          } catch {
            throw new Error(t.args + ' is not valid JSON for args')
          }
          try {
            expected = JSON.parse(t.expected)
          } catch {
            throw new Error(t.expected + ' is not valid JSON for expected')
          }
          return { args, expected, visible: t.visible, position: i + 1 }
        })
      }

      const data: TaskIn = {
        title,
        type,
        statement,
        function_name: type === 'algorithm' ? functionName : null,
        function_params: type === 'algorithm' ? functionParams || null : null,
        compare_mode: type === 'algorithm' ? compareMode : null,
        attempt_mode: attemptMode,
        max_attempts: attemptMode === 'limited' ? parseInt(maxAttempts) : null,
        time_best: attemptMode === 'unlimited' ? parseInt(timeBest) : null,
        time_avg: attemptMode === 'unlimited' ? parseInt(timeAvg) : null,
        time_worst: attemptMode === 'unlimited' ? parseInt(timeWorst) : null,
        test_time_limit: parseInt(testTimeLimit),
        checks:
          type === 'theoretical'
            ? {
                stdin: stdin || null,
                expected_stdout: expectedStdout || null,
                ast:
                  astRules.length > 0
                    ? astRules.map((r) => ({
                        rule: r.rule,
                        name: r.name || undefined,
                        value: r.value ? parseInt(r.value) : undefined,
                      }))
                    : null,
              }
            : null,
        tests: type === 'algorithm' ? parsedTests : [],
      }

      if (isNew) {
        await createTask(data)
      } else if (id) {
        await updateTask(id, data)
      }
      navigate('/staff/tasks')
    } catch (err: unknown) {
      const msg =
        err instanceof Error
          ? err.message
          : err &&
              typeof err === 'object' &&
              'response' in err &&
              (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
            ? String((err as { response: { data: { detail: string } } }).response.data.detail)
            : t('error.generic')
      setError(msg)
    } finally {
      setSaving(false)
    }
  }

  if (!auth) return null

  return (
    <div style={{ fontFamily: 'sans-serif', minHeight: '100vh', background: '#f5f5f5' }}>
      <StaffNav role={auth.role} fullName={auth.full_name} />
      <div style={{ padding: '1.5rem', maxWidth: '800px', margin: '0 auto' }}>
        <h2 style={{ margin: '0 0 1.5rem' }}>
          {isNew ? t('staff.tasks.new') : t('staff.tasks.edit')}
        </h2>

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

        <form onSubmit={handleSave} style={{ background: '#fff', padding: '1.5rem', borderRadius: '8px' }}>
          <Field label={t('staff.tasks.field_title')}>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
              style={inputStyle}
            />
          </Field>

          <Field label={t('staff.tasks.field_type')}>
            <select
              value={type}
              onChange={(e) => setType(e.target.value as 'algorithm' | 'theoretical')}
              style={inputStyle}
            >
              <option value="algorithm">{t('staff.tasks.type_algorithm')}</option>
              <option value="theoretical">{t('staff.tasks.type_theoretical')}</option>
            </select>
          </Field>

          <Field label={t('staff.tasks.field_statement')}>
            <textarea
              value={statement}
              onChange={(e) => setStatement(e.target.value)}
              rows={5}
              required
              style={{ ...inputStyle, resize: 'vertical' }}
            />
          </Field>

          {type === 'algorithm' && (
            <>
              <Field label={t('staff.tasks.field_function_name')}>
                <input
                  value={functionName}
                  onChange={(e) => setFunctionName(e.target.value)}
                  required
                  style={inputStyle}
                />
              </Field>
              <Field label={t('staff.tasks.field_function_params')}>
                <input
                  value={functionParams}
                  onChange={(e) => setFunctionParams(e.target.value)}
                  placeholder="e.g. nums, target"
                  style={inputStyle}
                />
              </Field>
              <Field label={t('staff.tasks.field_compare_mode')}>
                <select
                  value={compareMode}
                  onChange={(e) =>
                    setCompareMode(e.target.value as 'exact' | 'unordered' | 'float')
                  }
                  style={inputStyle}
                >
                  <option value="exact">exact</option>
                  <option value="unordered">unordered</option>
                  <option value="float">float</option>
                </select>
              </Field>
            </>
          )}

          <Field label={t('staff.tasks.field_attempt_mode')}>
            <select
              value={attemptMode}
              onChange={(e) => setAttemptMode(e.target.value as 'limited' | 'unlimited')}
              style={inputStyle}
            >
              <option value="limited">{t('staff.tasks.attempt_limited')}</option>
              <option value="unlimited">{t('staff.tasks.attempt_unlimited')}</option>
            </select>
          </Field>

          {attemptMode === 'limited' && (
            <Field label={t('staff.tasks.field_max_attempts')}>
              <input
                type="number"
                min={1}
                value={maxAttempts}
                onChange={(e) => setMaxAttempts(e.target.value)}
                style={inputStyle}
              />
            </Field>
          )}

          {attemptMode === 'unlimited' && (
            <div style={{ display: 'flex', gap: '1rem', marginBottom: '1rem' }}>
              <Field label={t('staff.tasks.time_best')}>
                <input
                  type="number"
                  min={1}
                  value={timeBest}
                  onChange={(e) => setTimeBest(e.target.value)}
                  style={{ ...inputStyle, width: '80px' }}
                />
              </Field>
              <Field label={t('staff.tasks.time_avg')}>
                <input
                  type="number"
                  min={1}
                  value={timeAvg}
                  onChange={(e) => setTimeAvg(e.target.value)}
                  style={{ ...inputStyle, width: '80px' }}
                />
              </Field>
              <Field label={t('staff.tasks.time_worst')}>
                <input
                  type="number"
                  min={1}
                  value={timeWorst}
                  onChange={(e) => setTimeWorst(e.target.value)}
                  style={{ ...inputStyle, width: '80px' }}
                />
              </Field>
            </div>
          )}

          <Field label={t('staff.tasks.field_test_time_limit')}>
            <input
              type="number"
              min={1}
              value={testTimeLimit}
              onChange={(e) => setTestTimeLimit(e.target.value)}
              style={{ ...inputStyle, width: '80px' }}
            />
          </Field>

          {type === 'theoretical' && (
            <>
              <Field label={t('staff.tasks.field_stdin')}>
                <textarea
                  value={stdin}
                  onChange={(e) => setStdin(e.target.value)}
                  rows={3}
                  style={{ ...inputStyle, resize: 'vertical', fontFamily: 'monospace' }}
                />
              </Field>
              <Field label={t('staff.tasks.field_expected_stdout')}>
                <textarea
                  value={expectedStdout}
                  onChange={(e) => setExpectedStdout(e.target.value)}
                  rows={3}
                  style={{ ...inputStyle, resize: 'vertical', fontFamily: 'monospace' }}
                />
              </Field>

              <div style={{ marginBottom: '1rem' }}>
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    marginBottom: '0.5rem',
                  }}
                >
                  <label style={{ fontWeight: 500, fontSize: '0.9rem' }}>
                    {t('staff.tasks.ast_rules')}
                  </label>
                  <button type="button" onClick={addAstRule} style={addBtnStyle}>
                    + {t('staff.tasks.add_rule')}
                  </button>
                </div>
                {astRules.map((rule, idx) => (
                  <div
                    key={idx}
                    style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.5rem', alignItems: 'center' }}
                  >
                    <select
                      value={rule.rule}
                      onChange={(e) => updateAstRule(idx, 'rule', e.target.value)}
                      style={{ padding: '0.4rem', border: '1px solid #ccc', borderRadius: '4px' }}
                    >
                      <option value="defines_function">defines_function</option>
                      <option value="defines_class">defines_class</option>
                      <option value="uses_loop">uses_loop</option>
                      <option value="uses_construct">uses_construct</option>
                      <option value="min_lines">min_lines</option>
                    </select>
                    <input
                      placeholder="name"
                      value={rule.name}
                      onChange={(e) => updateAstRule(idx, 'name', e.target.value)}
                      style={{ padding: '0.4rem', border: '1px solid #ccc', borderRadius: '4px', width: '120px' }}
                    />
                    <input
                      placeholder="value"
                      value={rule.value}
                      onChange={(e) => updateAstRule(idx, 'value', e.target.value)}
                      style={{ padding: '0.4rem', border: '1px solid #ccc', borderRadius: '4px', width: '80px' }}
                    />
                    <button
                      type="button"
                      onClick={() => removeAstRule(idx)}
                      style={{ padding: '0.3rem 0.6rem', background: '#fee', border: '1px solid #fcc', borderRadius: '4px', cursor: 'pointer', color: '#c00' }}
                    >
                      ✕
                    </button>
                  </div>
                ))}
              </div>
            </>
          )}

          {type === 'algorithm' && (
            <div style={{ marginBottom: '1rem' }}>
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  marginBottom: '0.5rem',
                }}
              >
                <label style={{ fontWeight: 500, fontSize: '0.9rem' }}>
                  {t('staff.tasks.test_cases')}
                </label>
                <button type="button" onClick={addTestRow} style={addBtnStyle}>
                  + {t('staff.tasks.add_test')}
                </button>
              </div>
              {tests.length === 0 && (
                <p style={{ color: '#666', fontSize: '0.9rem' }}>{t('staff.tasks.no_tests')}</p>
              )}
              {tests.map((test, idx) => (
                <div
                  key={idx}
                  style={{
                    display: 'flex',
                    gap: '0.5rem',
                    marginBottom: '0.5rem',
                    alignItems: 'center',
                    flexWrap: 'wrap',
                  }}
                >
                  <span style={{ fontSize: '0.8rem', color: '#666', minWidth: '20px' }}>
                    #{idx + 1}
                  </span>
                  <input
                    placeholder="args (JSON)"
                    value={test.args}
                    onChange={(e) => updateTest(idx, 'args', e.target.value)}
                    style={{
                      padding: '0.4rem',
                      border: '1px solid #ccc',
                      borderRadius: '4px',
                      fontFamily: 'monospace',
                      fontSize: '0.85rem',
                      flex: 1,
                      minWidth: '120px',
                    }}
                  />
                  <input
                    placeholder="expected (JSON)"
                    value={test.expected}
                    onChange={(e) => updateTest(idx, 'expected', e.target.value)}
                    style={{
                      padding: '0.4rem',
                      border: '1px solid #ccc',
                      borderRadius: '4px',
                      fontFamily: 'monospace',
                      fontSize: '0.85rem',
                      flex: 1,
                      minWidth: '120px',
                    }}
                  />
                  <label style={{ display: 'flex', alignItems: 'center', gap: '0.3rem', fontSize: '0.85rem' }}>
                    <input
                      type="checkbox"
                      checked={test.visible}
                      onChange={(e) => updateTest(idx, 'visible', e.target.checked)}
                    />
                    {t('staff.tasks.visible')}
                  </label>
                  <button
                    type="button"
                    onClick={() => removeTestRow(idx)}
                    style={{
                      padding: '0.3rem 0.6rem',
                      background: '#fee',
                      border: '1px solid #fcc',
                      borderRadius: '4px',
                      cursor: 'pointer',
                      color: '#c00',
                    }}
                  >
                    ✕
                  </button>
                </div>
              ))}
            </div>
          )}

          <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end' }}>
            <button
              type="button"
              onClick={() => navigate('/staff/tasks')}
              style={{
                padding: '0.6rem 1.2rem',
                border: '1px solid #ccc',
                borderRadius: '4px',
                background: '#fff',
                cursor: 'pointer',
              }}
            >
              {t('staff.cancel')}
            </button>
            <button
              type="submit"
              disabled={saving}
              style={{
                padding: '0.6rem 1.2rem',
                border: 'none',
                borderRadius: '4px',
                background: '#1a73e8',
                color: '#fff',
                cursor: saving ? 'wait' : 'pointer',
                opacity: saving ? 0.7 : 1,
              }}
            >
              {saving ? t('app.loading') : t('staff.save')}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div style={{ marginBottom: '1rem' }}>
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

const addBtnStyle: React.CSSProperties = {
  padding: '0.3rem 0.7rem',
  background: '#fff',
  border: '1px solid #1a73e8',
  borderRadius: '4px',
  color: '#1a73e8',
  cursor: 'pointer',
  fontSize: '0.85rem',
}
