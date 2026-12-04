import Dashboard from './Dashboard'
import { useAuth } from './AuthContext'
import LoginPage from './LoginPage'

export default function App() {
  const { api, signIn, signOut, user } = useAuth()
  if (!api || !user) return <LoginPage onLogin={signIn} />
  return <Dashboard api={api} onLogout={signOut} user={user} />
}
