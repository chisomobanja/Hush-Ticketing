import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useAuth } from '../auth'
import { BrandMark } from '../icons'
import { navigate, ErrorBanner } from '../ui'

export function AuthPage({ initialMode }: { initialMode: 'login' | 'register' }) {
  const { login, register } = useAuth()
  const [mode, setMode] = useState<'login' | 'register'>(initialMode)
  const [fullName, setFullName] = useState('')
  const [department, setDepartment] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    setMode(initialMode)
    setError(null)
  }, [initialMode])

  const switchMode = (next: 'login' | 'register') => {
    setMode(next)
    setError(null)
    navigate(next === 'login' ? '/login' : '/register')
  }

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    setError(null)
    if (mode === 'register') {
      if (password.length < 8) {
        setError('Password must be at least 8 characters long.')
        return
      }
      if (password !== confirmPassword) {
        setError('Passwords do not match.')
        return
      }
    }
    setBusy(true)
    try {
      if (mode === 'register') {
        await register({
          full_name: fullName.trim(),
          email: email.trim(),
          password,
          department: department.trim() || undefined,
        })
      }
      await login(email.trim(), password)
      navigate('/')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-shell">
      <div className="auth-box">
      <div className="auth-brand">
        <span className="brand-lockup">
          <BrandMark size={34} />
          <span className="brand-name">Hush</span>
        </span>
        <h1>IT Support Ticketing</h1>
        <p>Report issues, track progress, and resolve faster.</p>
      </div>
      <div className="card auth-card">
        <div className="tabs">
          <button
            type="button"
            className={`tab${mode === 'login' ? ' active' : ''}`}
            onClick={() => switchMode('login')}
          >
            Sign in
          </button>
          <button
            type="button"
            className={`tab${mode === 'register' ? ' active' : ''}`}
            onClick={() => switchMode('register')}
          >
            Create account
          </button>
        </div>

        <form onSubmit={onSubmit} className="stack">
          <ErrorBanner message={error} />
          {mode === 'register' && (
            <>
              <label className="field">
                <span>Full name</span>
                <input
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                  minLength={2}
                  maxLength={120}
                  placeholder="Jane Doe"
                />
              </label>
              <label className="field">
                <span>Department (optional)</span>
                <input
                  value={department}
                  onChange={(e) => setDepartment(e.target.value)}
                  maxLength={100}
                  placeholder="Finance"
                />
              </label>
            </>
          )}
          <label className="field">
            <span>Email</span>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              placeholder="you@company.com"
              autoComplete="email"
            />
          </label>
          <label className="field">
            <span>Password</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={mode === 'register' ? 8 : 1}
              placeholder="••••••••"
              autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
            />
          </label>
          {mode === 'register' && (
            <label className="field">
              <span>Confirm password</span>
              <input
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
                minLength={8}
                placeholder="••••••••"
                autoComplete="new-password"
              />
            </label>
          )}
          <button type="submit" className="btn btn-primary btn-block" disabled={busy}>
            {busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}
          </button>
        </form>
        <p className="auth-footnote muted">
          {mode === 'login' ? (
            <>
              New here?{' '}
              <button type="button" className="link-btn" onClick={() => switchMode('register')}>
                Create an account
              </button>
            </>
          ) : (
            <>
              Already registered?{' '}
              <button type="button" className="link-btn" onClick={() => switchMode('login')}>
                Sign in
              </button>
            </>
          )}
        </p>
      </div>
      </div>
    </div>
  )
}
