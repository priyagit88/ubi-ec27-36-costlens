import { createContext, useContext } from 'react'

// Who is logged in, shared with every page through React context (provided by AuthProvider).

export const AuthContext = createContext(null)

export function useAuth() {
  const auth = useContext(AuthContext)
  if (!auth) throw new Error('useAuth must be used inside <AuthProvider>')
  return auth
}
