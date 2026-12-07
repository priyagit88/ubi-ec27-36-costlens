import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { fetchMe, login as apiLogin, tokenStore, type User } from '../api'
import { log } from '../log'
import { AuthContext, type AuthState } from './AuthContext'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  // Only need to check something if a token was saved before (e.g. the page was refreshed).
  const [checking, setChecking] = useState(() => tokenStore.get() !== null)

  // After a refresh: ask the API who the saved token belongs to. Expired/invalid -> forget it.
  useEffect(() => {
    if (!tokenStore.get()) return
    fetchMe()
      .then((me) => {
        log.info('auth.session_restored', { userId: me.id, role: me.role })
        setUser(me)
      })
      .catch(() => {
        log.info('auth.session_expired')
        tokenStore.clear()
      })
      .finally(() => setChecking(false))
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    const response = await apiLogin(email, password) // throws ApiError on a wrong password
    tokenStore.set(response.access_token)
    log.info('auth.login', { userId: response.user.id, role: response.user.role })
    setUser(response.user)
  }, [])

  const logout = useCallback(() => {
    log.info('auth.logout', { userId: user?.id ?? null })
    tokenStore.clear()
    setUser(null)
  }, [user])

  const value = useMemo<AuthState>(() => ({ user, checking, login, logout }), [user, checking, login, logout])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
