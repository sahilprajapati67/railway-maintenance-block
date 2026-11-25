import { useState } from 'react'
import {
  useAdminUsers,
  useCreateAdminUser,
  useSettingsDepartments,
  useSettingsProfile,
  useSystemSettings,
  useUpdateAdminUserStatus,
} from '../../hooks/useSettings.js'
import StatusPill from '../../components/ui/StatusPill.jsx'
import DeptTag from '../../components/ui/DeptTag.jsx'
import './settings.css'

const ROLES = ['ADMIN', 'PLANNER', 'DEPARTMENT_COORDINATOR', 'REVIEWER']
const EMPTY_USER = {
  full_name: '',
  email: '',
  role: '',
  department_id: '',
  password: '',
}

function RetryableState({ loading, error, onRetry, loadingMessage }) {
  if (loading) {
    return <div className="settings-state" role="status"><span className="sr-only">{loadingMessage}</span><span className="settings-loading-skeleton" /><span className="settings-loading-skeleton" /></div>
  }
  if (error) {
    return (
      <div className="settings-error" role="alert">
        <span>{error.message}</span>
        <button type="button" className="settings-button" onClick={onRetry}>Retry</button>
      </div>
    )
  }
  return null
}

function SettingsCard({ title, children }) {
  return (
    <section className="settings-card" aria-label={title}>
      <h2>{title}</h2>
      {children}
    </section>
  )
}

function ProfileCard({ profileQuery, departmentsQuery }) {
  const profile = profileQuery.data
  const departments = departmentsQuery.data?.items ?? []
  const department = departments.find((item) => item.id === profile?.department_id)
  let departmentLabel = 'Not assigned'
  if (profile?.department_id) {
    departmentLabel = department?.name ?? (
      departmentsQuery.isError
        ? profile.department_id
        : 'Loading department…'
    )
  }

  return (
    <SettingsCard title="Profile">
      <RetryableState
        loading={profileQuery.isLoading}
        error={profileQuery.error}
        onRetry={() => profileQuery.refetch()}
        loadingMessage="Loading profile…"
      />
      {!profileQuery.isLoading && !profileQuery.isError && profile && (
        <dl className="settings-details">
          <dt>Name</dt><dd>{profile.full_name || 'Not set'}</dd>
          <dt>Email</dt><dd>{profile.email}</dd>
          <dt>Role</dt><dd><StatusPill status="info" label={profile.role} /></dd>
          <dt>Department</dt><dd>{department?.code ? <DeptTag code={department.code} /> : departmentLabel}</dd>
        </dl>
      )}
      {departmentsQuery.isError && profile?.department_id && (
        <p className="settings-muted" role="status">
          Department names are unavailable; showing the assigned department ID.
        </p>
      )}
    </SettingsCard>
  )
}

function SystemCard({ query }) {
  const system = query.data
  const defaults = system?.scheduler_defaults
  return (
    <SettingsCard title="System (read-only)">
      <RetryableState
        loading={query.isLoading}
        error={query.error}
        onRetry={() => query.refetch()}
        loadingMessage="Loading system information…"
      />
      {!query.isLoading && !query.isError && system && (
        <>
          <dl className="settings-details">
            <dt>App version</dt><dd>{system.app_version}</dd>
            <dt>Environment</dt><dd>{system.environment}</dd>
            <dt>API status</dt><dd>{system.api_status}</dd>
            <dt>Database status</dt><dd>{system.database_status}</dd>
            <dt>Readiness status</dt><dd>{system.readiness_status}</dd>
            <dt>Migration state</dt><dd>{system.migration_state}</dd>
            <dt>Current migration heads</dt><dd>{system.current_migration_heads.join(', ') || 'None'}</dd>
            <dt>Expected migration heads</dt><dd>{system.expected_migration_heads.join(', ') || 'None'}</dd>
            <dt>Connector backend</dt><dd>{system.connector_backend}</dd>
          </dl>
          <h3>Scheduler defaults</h3>
          <dl className="settings-details">
            <dt>Time limit (default / cap)</dt>
            <dd>{defaults.default_time_limit_seconds}s / {defaults.max_time_limit_seconds}s</dd>
            <dt>Train occupancy safety buffer</dt>
            <dd>{defaults.safety_buffer_minutes} minutes on each side</dd>
            <dt>Minimum maintenance window</dt><dd>{defaults.minimum_window_minutes} minutes</dd>
            <dt>Window-edge proximity</dt><dd>{defaults.window_edge_proximity_minutes} minutes</dd>
            {Object.entries(defaults.default_objective_weights).map(([name, value]) => (
              <div className="settings-pair" key={name}>
                <dt>{name.replaceAll('_', ' ')}</dt><dd>{value}</dd>
              </div>
            ))}
            {Object.entries(defaults.thresholds).map(([name, value]) => (
              <div className="settings-pair" key={name}>
                <dt>{name.replaceAll('_', ' ')}</dt><dd>{value}{name.endsWith('_pct') ? '%' : name.endsWith('_minutes') ? ' minutes' : ''}</dd>
              </div>
            ))}
          </dl>
        </>
      )}
    </SettingsCard>
  )
}

function AdminUsersCard({
  currentUser,
  usersQuery,
  departments,
  departmentsQuery,
  createMutation,
  statusMutation,
}) {
  const [form, setForm] = useState(EMPTY_USER)
  const [formError, setFormError] = useState('')
  const [statusError, setStatusError] = useState('')
  const [notice, setNotice] = useState('')

  function updateField(event) {
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }))
  }

  async function handleCreate(event) {
    event.preventDefault()
    setFormError('')
    setNotice('')
    const passwordIsValid = form.password.length >= 12
      && new TextEncoder().encode(form.password).length <= 72
      && /[A-Z]/.test(form.password)
      && /[a-z]/.test(form.password)
      && /\d/.test(form.password)
    if (!passwordIsValid) {
      setFormError('Password must be 12-72 UTF-8 bytes and include uppercase, lowercase, and a digit.')
      return
    }
    if (!form.email.trim() || !form.role) {
      setFormError('Email and role are required.')
      return
    }
    try {
      const created = await createMutation.mutateAsync({
        email: form.email.trim(),
        full_name: form.full_name.trim() || null,
        role: form.role,
        department_id: form.department_id || null,
        password: form.password,
      })
      setForm(EMPTY_USER)
      setNotice(`Created user ${created.email}.`)
    } catch (error) {
      setFormError(error.message || 'The user could not be created.')
    }
  }

  async function handleStatusChange(user) {
    setStatusError('')
    setNotice('')
    try {
      const updated = await statusMutation.mutateAsync({
        userId: user.id,
        isActive: !user.is_active,
      })
      setNotice(`${updated.email} is now ${updated.is_active ? 'active' : 'inactive'}.`)
    } catch (error) {
      setStatusError(error.message || 'The account status could not be updated.')
    }
  }

  return (
    <SettingsCard title="User management (ADMIN only)">
      <form className="settings-user-form" onSubmit={handleCreate} noValidate>
        <label>
          Name
          <input name="full_name" value={form.full_name} onChange={updateField} maxLength={160} />
        </label>
        <label>
          Email
          <input name="email" type="email" autoComplete="email" required value={form.email} onChange={updateField} />
        </label>
        <label>
          Role
          <select name="role" required value={form.role} onChange={updateField}>
            <option value="">Select role</option>
            {ROLES.map((role) => <option key={role} value={role}>{role}</option>)}
          </select>
        </label>
        <label>
          Department (optional)
          <select
            name="department_id"
            value={form.department_id}
            onChange={updateField}
            disabled={departmentsQuery.isLoading || departmentsQuery.isError}
          >
            <option value="">No department</option>
            {departments.map((department) => (
              <option key={department.id} value={department.id}>
                {department.name} ({department.code})
              </option>
            ))}
          </select>
        </label>
        <label>
          Password
          <input
            name="password"
            type="password"
            autoComplete="new-password"
            required
            minLength={12}
            maxLength={72}
            value={form.password}
            onChange={updateField}
            aria-describedby="settings-password-rule"
          />
          <small id="settings-password-rule">12-72 UTF-8 bytes, with uppercase, lowercase, and a digit.</small>
        </label>
        <button type="submit" className="settings-button" disabled={createMutation.isPending}>
          {createMutation.isPending ? 'Creating…' : 'Create user'}
        </button>
      </form>
      {departmentsQuery.isError && (
        <div className="settings-error" role="alert">
          <span>{departmentsQuery.error.message}</span>
          <button type="button" className="settings-button" onClick={() => departmentsQuery.refetch()}>
            Retry departments
          </button>
        </div>
      )}
      {formError && <p className="settings-error-text" role="alert">{formError}</p>}
      {statusError && <p className="settings-error-text" role="alert">{statusError}</p>}
      {notice && <p className="settings-success" role="status">{notice}</p>}

      <h3>Existing users</h3>
      <RetryableState
        loading={usersQuery.isLoading}
        error={usersQuery.error}
        onRetry={() => usersQuery.refetch()}
        loadingMessage="Loading users…"
      />
      {!usersQuery.isLoading && !usersQuery.isError && usersQuery.data?.items.length === 0 && (
        <p className="settings-state" role="status">No users found.</p>
      )}
      {!usersQuery.isLoading && !usersQuery.isError && usersQuery.data?.items.length > 0 && (
        <div className="settings-table-wrap">
          <table className="settings-table">
            <thead>
              <tr><th>Email</th><th>Role</th><th>Department</th><th>Active</th><th>Action</th></tr>
            </thead>
            <tbody>
              {usersQuery.data.items.map((user) => {
                const selfDeactivation = user.id === currentUser.id && user.is_active
                return (
                  <tr key={user.id}>
                    <td>{user.email}</td>
                    <td>{user.role}</td>
                    <td>{user.department_name || '—'}</td>
                    <td><StatusPill status={user.is_active ? 'success' : 'muted'} label={user.is_active ? 'Active' : 'Inactive'} /></td>
                    <td>
                      <button
                        type="button"
                        className="settings-button"
                        onClick={() => handleStatusChange(user)}
                        disabled={statusMutation.isPending || selfDeactivation}
                        title={selfDeactivation ? 'You cannot deactivate your own account.' : undefined}
                        aria-label={`${user.is_active ? 'Deactivate' : 'Activate'} user ${user.email}`}
                      >
                        {user.is_active ? 'Deactivate' : 'Activate'}
                      </button>
                      {selfDeactivation && <small className="settings-muted">You cannot deactivate yourself.</small>}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </SettingsCard>
  )
}

export default function SettingsPage() {
  const profileQuery = useSettingsProfile()
  const systemQuery = useSystemSettings()
  const departmentsQuery = useSettingsDepartments()
  const isAdmin = profileQuery.data?.role === 'ADMIN'
  const usersQuery = useAdminUsers(isAdmin)
  const createMutation = useCreateAdminUser()
  const statusMutation = useUpdateAdminUserStatus()
  const currentUser = profileQuery.data

  return (
    <main className="settings-page">
      <header className="settings-header">
        <h1 className="text-page-heading text-rs-text font-bold">Settings</h1>
        <p className="text-rs-muted text-sm">
          Profile and read-only system configuration. No preference toggles are available.
        </p>
      </header>
      <div className="settings-grid">
        <ProfileCard profileQuery={profileQuery} departmentsQuery={departmentsQuery} />
        <SystemCard query={systemQuery} />
        {isAdmin && currentUser && (
          <AdminUsersCard
            currentUser={currentUser}
            usersQuery={usersQuery}
            departments={departmentsQuery.data?.items ?? []}
            departmentsQuery={departmentsQuery}
            createMutation={createMutation}
            statusMutation={statusMutation}
          />
        )}
      </div>
    </main>
  )
}
