import { useState, useEffect } from 'react'
import client from '../api/client'

export interface StaffAuthState {
  id: string
  role: 'admin' | 'teacher'
  full_name: string
}

let cachedAuth: StaffAuthState | null = null

export function useStaffAuth() {
  const [auth, setAuth] = useState<StaffAuthState | null>(cachedAuth)
  const [loading, setLoading] = useState(cachedAuth === null)

  useEffect(() => {
    if (cachedAuth !== null) {
      setAuth(cachedAuth)
      setLoading(false)
      return
    }
    client
      .get<StaffAuthState>('/auth/staff/me')
      .then((res) => {
        cachedAuth = res.data
        setAuth(res.data)
      })
      .catch(() => {
        cachedAuth = null
        setAuth(null)
      })
      .finally(() => setLoading(false))
  }, [])

  function setStaffAuth(data: StaffAuthState | null) {
    cachedAuth = data
    setAuth(data)
  }

  return { auth, loading, setStaffAuth }
}

export function clearStaffAuth() {
  cachedAuth = null
}
