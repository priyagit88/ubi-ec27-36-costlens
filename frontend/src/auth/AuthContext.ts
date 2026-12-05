import { createContext, useContext } from 'react'
import type { User } from '../api'

// Who is logged in, shared with every page through React context (provided by AuthProvider).
export type AuthState = {
  user: User | null
  checking: boolean // true while a saved token is being checked after a page refresh
  login: (email: string, password: string) => Promise<void>
  logout: () => void
}

export const AuthContext = createContext<AuthState | null>(null)

export function useAuth(): AuthState {
  const auth = useContext(AuthContext)
  if (!auth) throw new Error('useAuth must be used inside <AuthProvider>')
  return auth
}
