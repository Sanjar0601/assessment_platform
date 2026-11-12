import { Navigate } from 'react-router-dom'
import { useStaffAuth } from '../hooks/useStaffAuth'

interface Props {
  children: React.ReactNode
  adminOnly?: boolean
}

export default function StaffGuard({ children, adminOnly }: Props) {
  const { auth, loading } = useStaffAuth()

  if (loading) {
    return <div style={{ padding: '2rem' }}>Loading...</div>
  }

  if (!auth) {
    return <Navigate to="/staff/login" replace />
  }

  if (adminOnly && auth.role !== 'admin') {
    return <Navigate to="/staff/tasks" replace />
  }

  return <>{children}</>
}
