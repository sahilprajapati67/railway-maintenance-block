import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { apiFetch } from '../../lib/apiClient.js'
import { storeAuth } from '../../lib/authStore.js'

export default function LoginPage() {
  const navigate = useNavigate()
  const [email, setEmail] = useState('planner@railsync.demo')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function submit(event) {
    event.preventDefault()
    setLoading(true)
    setError('')
    try {
      const body = new URLSearchParams({ username: email, password })
      const data = await apiFetch('/api/v1/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body,
      })
      storeAuth(data.access_token, { email, role: data.role })
      navigate('/', { replace: true })
    } catch (err) {
      setError(err.message || 'Login failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="min-h-screen flex items-center justify-center bg-rs-bg px-4">
      <form onSubmit={submit} className="w-full max-w-sm bg-rs-surface border border-rs-border rounded-lg p-6 shadow-rs-md" aria-label="Login">
        <div className="mb-6">
          <span className="inline-block mb-3 text-xs font-semibold text-rs-amber border border-rs-amber/30 rounded px-2 py-1">SIMULATED</span>
          <h1 className="text-page-heading font-bold">RailSync</h1>
          <p className="text-sm text-rs-muted mt-1">Sign in to the demo control centre</p>
        </div>
        <label className="block text-sm mb-4">
          Email
          <input className="mt-1 w-full rounded border border-rs-border bg-rs-bg px-3 py-2" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="username" />
        </label>
        <label className="block text-sm mb-4">
          Password
          <input className="mt-1 w-full rounded border border-rs-border bg-rs-bg px-3 py-2" type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" />
        </label>
        {error && <p role="alert" className="text-sm text-rs-red mb-3">{error}</p>}
        <button disabled={loading} className="w-full rounded bg-rs-cyan text-rs-bg font-semibold py-2 disabled:opacity-50" type="submit">
          {loading ? 'Signing in...' : 'Sign in'}
        </button>
      </form>
    </main>
  )
}
