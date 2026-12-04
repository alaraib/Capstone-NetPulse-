import { useState, type FormEvent } from 'react'
import { Activity, Eye, EyeOff, ShieldCheck } from 'lucide-react'
import { ApiError, type LoginCredentials } from './api'
import './login.css'

type Props = {
  onLogin: (credentials: LoginCredentials) => Promise<void>
}

export default function LoginPage({ onLogin }: Props) {
  const [passwordVisible, setPasswordVisible] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return
    const form = event.currentTarget
    const values = new FormData(form)
    const credentials = {
      username: String(values.get('username') ?? '').trim(),
      password: String(values.get('password') ?? ''),
    }
    if (!credentials.username || !credentials.password) {
      setError('Enter your username and password.')
      return
    }

    setError('')
    setSubmitting(true)
    try {
      await onLogin(credentials)
      form.reset()
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) {
        setError('The username or password is incorrect.')
      } else if (failure instanceof ApiError && failure.status === 422) {
        setError('Check the username and password fields.')
      } else {
        setError('Unable to sign in right now. Check your connection and try again.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="login-page">
      <section className="login-panel" aria-labelledby="login-title">
        <div className="login-brand">
          <span className="login-brand-mark"><Activity size={21} strokeWidth={2.2} /></span>
          <span>NETPULSE <small>NETWORK OPERATIONS</small></span>
        </div>
        <div className="login-heading">
          <div className="login-eyebrow"><ShieldCheck size={14} /> SECURE WORKSPACE</div>
          <h1 id="login-title">Welcome back</h1>
          <p>Sign in to manage your network inventory.</p>
        </div>
        <form className="login-form" onSubmit={handleSubmit}>
          <label htmlFor="login-username">Username</label>
          <input
            autoComplete="username"
            autoCapitalize="none"
            id="login-username"
            maxLength={80}
            name="username"
            required
          />
          <label htmlFor="login-password">Password</label>
          <div className="login-password-field">
            <input
              autoComplete="current-password"
              id="login-password"
              maxLength={255}
              name="password"
              required
              type={passwordVisible ? 'text' : 'password'}
            />
            <button
              aria-label={passwordVisible ? 'Hide password' : 'Show password'}
              className="password-visibility"
              onClick={() => setPasswordVisible((visible) => !visible)}
              title={passwordVisible ? 'Hide password' : 'Show password'}
              type="button"
            >
              {passwordVisible ? <EyeOff size={17} /> : <Eye size={17} />}
            </button>
          </div>
          {error && <p className="login-error" role="alert">{error}</p>}
          <button className="login-submit" disabled={submitting} type="submit">
            {submitting ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
        <p className="login-footnote">Use an account provisioned by your NetPulse administrator.</p>
      </section>
      <footer className="login-footer">NETPULSE <span>•</span> DEVICE OPERATIONS</footer>
    </main>
  )
}
