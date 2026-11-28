import { Link, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import client from '../api/client'

interface Props {
  role: 'admin' | 'teacher'
  fullName: string
}

export default function StaffNav({ role, fullName }: Props) {
  const { t } = useTranslation()
  const navigate = useNavigate()

  async function handleLogout() {
    try {
      await client.post('/auth/staff/logout')
    } catch {
      // ignore errors
    }
    navigate('/login')
  }

  const linkStyle: React.CSSProperties = {
    color: '#fff',
    textDecoration: 'none',
    padding: '0.4rem 0.8rem',
    borderRadius: '4px',
    fontSize: '0.9rem',
  }

  return (
    <nav
      style={{
        background: '#1a73e8',
        padding: '0 1rem',
        display: 'flex',
        alignItems: 'center',
        gap: '0.25rem',
        height: '48px',
      }}
    >
      <span style={{ color: '#fff', fontWeight: 700, marginRight: '1rem', fontSize: '1rem' }}>
        {t('app.title')}
      </span>
      <Link to="/staff/tasks" style={linkStyle}>
        {t('staff.nav.tasks')}
      </Link>
      <Link to="/staff/assessments" style={linkStyle}>
        {t('staff.nav.assessments')}
      </Link>
      {role === 'admin' && (
        <>
          <Link to="/staff/admin/staff" style={linkStyle}>
            {t('staff.nav.staff')}
          </Link>
          <Link to="/staff/admin/groups" style={linkStyle}>
            {t('staff.nav.groups')}
          </Link>
          <Link to="/staff/admin/courses" style={linkStyle}>
            {t('staff.nav.courses')}
          </Link>
        </>
      )}
      <div style={{ flex: 1 }} />
      <span style={{ color: '#fff', fontSize: '0.9rem', marginRight: '0.5rem' }}>
        {fullName}
      </span>
      <button
        onClick={handleLogout}
        style={{
          background: 'transparent',
          border: '1px solid rgba(255,255,255,0.5)',
          color: '#fff',
          padding: '0.3rem 0.8rem',
          borderRadius: '4px',
          cursor: 'pointer',
          fontSize: '0.9rem',
        }}
      >
        {t('nav.logout')}
      </button>
    </nav>
  )
}
