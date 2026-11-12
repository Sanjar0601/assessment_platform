import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { startSession } from '../api/student'

export default function PreStart() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { id } = useParams<{ id: string }>()
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState('')

  async function handleStart() {
    if (!id) return
    setStarting(true)
    setError('')

    try {
      // Enter fullscreen first
      await document.documentElement.requestFullscreen()
    } catch {
      // fullscreen might fail in some contexts (like Playwright)
      // continue anyway
    }

    try {
      const res = await startSession(id)
      navigate(`/sessions/${res.session_id}`)
    } catch (err: unknown) {
      setError(
        err &&
          typeof err === 'object' &&
          'response' in err &&
          (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
          ? String(
              (err as { response?: { data?: { detail?: string } } }).response?.data
                ?.detail,
            )
          : t('error.generic'),
      )
      setStarting(false)
      // exit fullscreen if start failed
      if (document.fullscreenElement) {
        document.exitFullscreen().catch(() => undefined)
      }
    }
  }

  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        fontFamily: 'sans-serif',
        background: '#f5f5f5',
      }}
    >
      <div
        style={{
          background: '#fff',
          padding: '2.5rem',
          borderRadius: '8px',
          boxShadow: '0 2px 8px rgba(0,0,0,0.1)',
          maxWidth: '480px',
          width: '100%',
        }}
      >
        <h2 style={{ marginTop: 0 }}>{t('prestart.title')}</h2>

        <ul
          style={{
            listStyle: 'none',
            padding: 0,
            margin: '0 0 2rem 0',
            display: 'flex',
            flexDirection: 'column',
            gap: '0.75rem',
          }}
        >
          {[
            'rule_fullscreen',
            'rule_tabs',
            'rule_paste',
            'rule_rightclick',
            'rule_strikes',
          ].map((rule) => (
            <li
              key={rule}
              style={{
                padding: '0.75rem 1rem',
                background: '#f0f4ff',
                borderLeft: '3px solid #1a73e8',
                borderRadius: '0 4px 4px 0',
              }}
            >
              {t(`prestart.${rule}`)}
            </li>
          ))}
        </ul>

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

        <button
          onClick={handleStart}
          disabled={starting}
          style={{
            width: '100%',
            padding: '0.9rem',
            background: '#1a73e8',
            color: '#fff',
            border: 'none',
            borderRadius: '4px',
            fontSize: '1rem',
            cursor: starting ? 'wait' : 'pointer',
            opacity: starting ? 0.7 : 1,
          }}
        >
          {starting ? t('prestart.starting') : t('prestart.enter_start')}
        </button>
      </div>
    </div>
  )
}
