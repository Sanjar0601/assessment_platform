import { useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'

function isSupportedBrowser(): boolean {
  const ua = navigator.userAgent
  return /Chrome\//.test(ua) || /Edg\//.test(ua)
}

export default function BrowserCheck() {
  const navigate = useNavigate()
  const { t } = useTranslation()
  const supported = isSupportedBrowser()

  useEffect(() => {
    if (supported) {
      navigate('/login', { replace: true })
    }
  }, [supported, navigate])

  if (supported) {
    return null
  }

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        minHeight: '100vh',
        fontFamily: 'sans-serif',
        padding: '2rem',
        textAlign: 'center',
      }}
    >
      <div>
        <h1 style={{ marginBottom: '1rem' }}>{t('app.title')}</h1>
        <p style={{ fontSize: '1.2rem', color: '#c00' }}>{t('error.browser')}</p>
      </div>
    </div>
  )
}
