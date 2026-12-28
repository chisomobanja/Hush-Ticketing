import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { api, getStoredUser, getToken, setStoredSession } from './api'
import type { User } from './types'

interface AuthContextValue {
  user: User | null
  loading: boolean
  login: (email: string, password: string) => Promise<User>
  register: (payload: { full_name: string; email: string; password: string; department?: string }) => Promise<void>
  logout: () => void
  refresh: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

interface LoginResponse {
  access_token: string
  user: User
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(() => getStoredUser<User>())
  const [loading, setLoading] = useState<boolean>(() => Boolean(getToken()))

  const logout = useCallback(() => {
    setStoredSession(null, null)
    setUser(null)
    if (!window.location.hash.startsWith('#/login')) {
      window.location.hash = '/login'
    }
  }, [])

  const refresh = useCallback(async () => {
    if (!getToken()) {
      setUser(null)
      setLoading(false)
      return
    }
    try {
      const data = await api.get<{ user: User }>('/api/auth/me')
      setUser(data.user)
      setStoredSession(getToken(), data.user)
    } catch {
      setStoredSession(null, null)
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refresh()
  }, [refresh])

  useEffect(() => {
    const onUnauthorized = () => logout()
    window.addEventListener('hush:unauthorized', onUnauthorized)
    return () => window.removeEventListener('hush:unauthorized', onUnauthorized)
  }, [logout])

  const login = useCallback(async (email: string, password: string) => {
    const data = await api.authPost<LoginResponse>('/api/auth/login', { email, password })
    setStoredSession(data.access_token, data.user)
    setUser(data.user)
    setLoading(false)
    return data.user
  }, [])

  const register = useCallback(
    async (payload: { full_name: string; email: string; password: string; department?: string }) => {
      await api.authPost('/api/auth/register', payload)
    },
    [],
  )

  const value = useMemo(
    () => ({ user, loading, login, register, logout, refresh }),
    [user, loading, login, register, logout, refresh],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
