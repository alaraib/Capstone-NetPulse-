import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import { getCurrentUser, login, type AuthUser, type AuthenticatedApiClient, type LoginCredentials, createApiClient } from './api'

type AuthContextValue = {
  user: AuthUser | null
  api: AuthenticatedApiClient | null
  signIn: (credentials: LoginCredentials) => Promise<void>
  signOut: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<{ accessToken: string; user: AuthUser } | null>(null)

  const signOut = useCallback(() => {
    setSession(null)
  }, [])

  const signIn = useCallback(async (credentials: LoginCredentials) => {
    const tokenResponse = await login(credentials)
    const user = await getCurrentUser(tokenResponse.access_token)
    if (!user.is_active) throw new Error('This account is inactive.')
    setSession({ accessToken: tokenResponse.access_token, user })
  }, [])

  const api = useMemo(
    () => session ? createApiClient(session.accessToken, signOut) : null,
    [session, signOut],
  )
  const value = useMemo(
    () => ({ user: session?.user ?? null, api, signIn, signOut }),
    [session, api, signIn, signOut],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside AuthProvider')
  return context
}
