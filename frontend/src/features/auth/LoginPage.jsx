import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { apiFetch } from '../../lib/apiClient.js'
import { storeAuth } from '../../lib/authStore.js'

export default function LoginPage() {
  const navigate = useNavigate()
  const [email, setEmail] = useState('planner@railsync.demo')
  const [password, setPassword] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [loading, setLoading] = useState(false)

  function validate() {
    const errors = {}
    if (!email.trim()) {
      errors.email = 'Email is required'
    } else if (!email.includes('@')) {
      errors.email = 'Enter a valid email address'
    }
    if (!password) {
      errors.password = 'Password is required'
    }
    setFieldErrors(errors)
    return Object.keys(errors).length === 0
  }

  async function submit(event) {
    event.preventDefault()
    setServerError('')
    if (!validate()) return

    setLoading(true)
    try {
      const body = new URLSearchParams({ username: email, password })
      const data = await apiFetch('/api/v1/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body,
      })
      storeAuth(data.access_token, { email, role: data.role })
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setServerError(err.message || 'Login failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main
      className="min-h-screen flex flex-col md:flex-row bg-rs-bg bg-cover bg-center bg-fixed"
      style={{ backgroundImage: "url('/images/network-bg.jpg')" }}
    >
      {/* Brand panel on the left (dark blue hero gradient per §3 & §6) */}
      <div className="w-full md:w-5/12 bg-gradient-to-br from-rs-hero-from/85 to-rs-hero-to/85 backdrop-blur-sm text-white p-8 md:p-12 flex flex-col justify-between">
        <div>
          <div className="flex items-center gap-3">
            <img
              src="/images/logo.png"
              alt="RailSync"
              className="h-9 w-auto rounded-lg object-contain"
            />
            <span className="text-xl font-bold tracking-tight">RailSync</span>
          </div>
          <div className="mt-12 md:mt-24">
            <span className="inline-block px-2.5 py-1 text-xs font-semibold rounded bg-white/10 text-rs-hero-accent border border-white/20 mb-4">
              SIMULATED WORKSPACE
            </span>
            <h1 className="text-2xl md:text-3xl font-extrabold tracking-tight leading-tight">
              AI-assisted Railway Maintenance & Block Scheduling
            </h1>
            <p className="mt-4 text-sm text-slate-200 leading-relaxed">
              Decision support and optimization for corridor maintenance windows and train traffic management.
            </p>
          </div>
        </div>
        <div className="mt-12 pt-6 border-t border-white/10 text-xs text-slate-300">
          <p>Academic prototype — simulated data — not connected to railway systems</p>
        </div>
      </div>

      {/* Form card on the right */}
      <div className="w-full md:w-7/12 flex items-center justify-center p-6 md:p-12">
        <div className="w-full max-w-md bg-rs-surface border border-rs-border rounded-xl p-8 shadow-card">
          <div className="mb-6">
            <h2 className="text-xl font-bold text-rs-text">Sign In</h2>
            <p className="text-sm text-rs-muted mt-1">
              Enter your credentials to access the workspace
            </p>
          </div>

          {serverError && (
            <div role="alert" className="mb-5 p-3 rounded-lg bg-rs-danger-soft text-rs-danger border border-rs-danger/20 text-sm">
              {serverError}
            </div>
          )}

          <form onSubmit={submit} aria-label="Login" noValidate>
            <div className="mb-4">
              <label htmlFor="login-email" className="block text-sm font-medium text-rs-text mb-1">
                Email
              </label>
              <input
                id="login-email"
                type="email"
                className={`w-full rounded-lg border px-3 py-2 text-sm bg-rs-surface-alt focus:outline-none focus:ring-2 focus:ring-rs-focus ${
                  fieldErrors.email ? 'border-rs-danger' : 'border-rs-border'
                }`}
                value={email}
                onChange={(event) => {
                  setEmail(event.target.value)
                  if (fieldErrors.email) setFieldErrors((prev) => ({ ...prev, email: '' }))
                }}
                autoComplete="username"
              />
              {fieldErrors.email && (
                <p className="mt-1 text-xs text-rs-danger">{fieldErrors.email}</p>
              )}
            </div>

            <div className="mb-6">
              <label htmlFor="login-password" className="block text-sm font-medium text-rs-text mb-1">
                Password
              </label>
              <input
                id="login-password"
                type="password"
                className={`w-full rounded-lg border px-3 py-2 text-sm bg-rs-surface-alt focus:outline-none focus:ring-2 focus:ring-rs-focus ${
                  fieldErrors.password ? 'border-rs-danger' : 'border-rs-border'
                }`}
                value={password}
                onChange={(event) => {
                  setPassword(event.target.value)
                  if (fieldErrors.password) setFieldErrors((prev) => ({ ...prev, password: '' }))
                }}
                autoComplete="current-password"
              />
              {fieldErrors.password && (
                <p className="mt-1 text-xs text-rs-danger">{fieldErrors.password}</p>
              )}
            </div>

            <button
              disabled={loading}
              className="w-full rounded-lg bg-[#1E4FD8] hover:bg-[#1A44B8] text-white font-semibold py-2.5 px-4 text-sm transition-colors disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-[#1E4FD8] focus:ring-offset-2"
              type="submit"
            >
              {loading ? 'Signing in...' : 'Sign in'}
            </button>
          </form>

          <div className="mt-6 pt-5 border-t border-rs-border flex items-center justify-between text-xs text-rs-muted">
            <Link to="/" className="text-rs-primary hover:underline font-medium">
              ← Back to home
            </Link>
            <Link to="/demo" className="text-rs-primary hover:underline font-medium">
              Demo credentials →
            </Link>
          </div>
        </div>
      </div>
    </main>
  )
}
