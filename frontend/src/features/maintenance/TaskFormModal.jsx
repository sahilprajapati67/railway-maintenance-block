import { useState } from 'react'
import {
  useCreateMaintenanceTask,
  useMaintenanceAssets,
  useUpdateMaintenanceTask,
} from '../../hooks/useMaintenance.js'
import {
  KNOWN_EQUIPMENT,
  KNOWN_SKILLS,
  SEVERITIES,
  URGENCIES,
  serverFieldErrors,
  taskPayload,
  validateMaintenanceForm,
} from './maintenanceUtils.js'

function localDateTime(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const offset = date.getTimezoneOffset() * 60_000
  return new Date(date.getTime() - offset).toISOString().slice(0, 16)
}

function initialValues(task, user) {
  return {
    title: task?.title ?? '',
    description: task?.description ?? '',
    department_id: task?.department_id ?? user?.department_id ?? '',
    section_id: task?.section_id ?? '',
    asset_id: task?.asset_id ?? '',
    defect_category: task?.defect_category ?? '',
    severity: task?.severity ?? 'MEDIUM',
    urgency: task?.urgency ?? 'SOON',
    estimated_duration_minutes: task?.estimated_duration_minutes ?? 60,
    reported_at: localDateTime(task?.reported_at ?? new Date()),
    due_at: localDateTime(task?.due_at),
    required_skills: task?.required_skills ?? [],
    required_equipment: task?.required_equipment ?? [],
    earliest_start_at: localDateTime(task?.earliest_start_at),
    latest_finish_at: localDateTime(task?.latest_finish_at),
  }
}

function FieldError({ children }) {
  return children ? <span className="maintenance-field-error">{children}</span> : null
}

function MultiSelect({ label, value, options, onChange, error }) {
  return (
    <label className="maintenance-field">
      <span>{label}</span>
      <select
        multiple
        value={value}
        onChange={(event) => onChange(Array.from(event.target.selectedOptions, (option) => option.value))}
        className="maintenance-input maintenance-multiselect"
      >
        {options.map((option) => <option key={option} value={option}>{option.replaceAll('_', ' ')}</option>)}
      </select>
      <small className="text-rs-muted">Use Ctrl/Cmd to select multiple.</small>
      <FieldError>{error}</FieldError>
    </label>
  )
}

export default function TaskFormModal({ task, user, references, onClose, onSaved }) {
  const [values, setValues] = useState(() => initialValues(task, user))
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState('')
  const createTask = useCreateMaintenanceTask()
  const updateTask = useUpdateMaintenanceTask()
  const saveMutation = task ? updateTask : createTask
  const assetsQuery = useMaintenanceAssets(values.section_id)
  const departments = references?.departments ?? []
  const sections = references?.sections ?? []
  const assets = assetsQuery.data?.items ?? []
  const coordinator = user?.role === 'DEPARTMENT_COORDINATOR'

  function setField(name, value) {
    setValues((current) => ({
      ...current,
      [name]: value,
      ...(name === 'section_id' ? { asset_id: '' } : {}),
    }))
    setErrors((current) => ({ ...current, [name]: undefined, ...(name === 'section_id' ? { asset_id: undefined } : {}) }))
    setFormError('')
  }

  async function submit(event) {
    event.preventDefault()
    const nextErrors = validateMaintenanceForm(values)
    if (coordinator && values.department_id !== user.department_id) {
      nextErrors.department_id = 'Coordinators can only create or edit tasks in their own department.'
    }
    if (Object.keys(nextErrors).length) {
      setErrors(nextErrors)
      setFormError('Review the highlighted fields before saving.')
      return
    }

    setErrors({})
    setFormError('')
    const payload = taskPayload(values)
    try {
      const saved = task
        ? await updateTask.mutateAsync({ taskId: task.id, payload })
        : await createTask.mutateAsync(payload)
      onSaved(saved)
    } catch (error) {
      setErrors(serverFieldErrors(error))
      setFormError(error.message || 'The task could not be saved.')
    }
  }

  const busy = saveMutation.isPending

  return (
    <div className="maintenance-overlay" role="presentation" onMouseDown={(event) => {
      if (event.target === event.currentTarget) onClose()
    }}>
      <section className="maintenance-modal" role="dialog" aria-modal="true" aria-labelledby="maintenance-form-title">
        <header className="maintenance-panel-header">
          <div>
            <p className="maintenance-eyebrow">{task ? 'UPDATE REQUEST' : 'NEW REQUEST'}</p>
            <h2 id="maintenance-form-title">{task ? `Edit ${task.task_code}` : 'Create maintenance task'}</h2>
          </div>
          <button type="button" className="maintenance-icon-button" aria-label="Close form" onClick={onClose}>×</button>
        </header>

        <form className="maintenance-form" onSubmit={submit} noValidate>
          <div className="maintenance-form-grid">
            <label className="maintenance-field maintenance-span-2">
              <span>Task title</span>
              <input className="maintenance-input" value={values.title} onChange={(event) => setField('title', event.target.value)} />
              <FieldError>{errors.title}</FieldError>
            </label>
            <label className="maintenance-field">
              <span>Department</span>
              <select
                className="maintenance-input"
                value={values.department_id}
                disabled={coordinator}
                onChange={(event) => setField('department_id', event.target.value)}
              >
                <option value="">Select department</option>
                {departments.map((department) => (
                  <option key={department.id} value={department.id}>{department.code} · {department.name}</option>
                ))}
              </select>
              {coordinator && <small className="text-rs-muted">Locked to your department.</small>}
              <FieldError>{errors.department_id}</FieldError>
            </label>
            <label className="maintenance-field">
              <span>Section</span>
              <select className="maintenance-input" value={values.section_id} onChange={(event) => setField('section_id', event.target.value)}>
                <option value="">Select section</option>
                {sections.map((section) => (
                  <option key={section.id} value={section.id}>{section.section_code}</option>
                ))}
              </select>
              <FieldError>{errors.section_id}</FieldError>
            </label>
            <label className="maintenance-field">
              <span>Asset</span>
              <select
                className="maintenance-input"
                value={values.asset_id}
                disabled={!values.section_id || assetsQuery.isLoading}
                onChange={(event) => setField('asset_id', event.target.value)}
              >
                <option value="">{values.section_id ? 'Select asset' : 'Select a section first'}</option>
                {assets.map((asset) => (
                  <option key={asset.id} value={asset.id}>{asset.asset_code} · {asset.name}</option>
                ))}
              </select>
              {assetsQuery.isError && <small className="text-rs-red">Assets could not be loaded. Change the section or retry.</small>}
              <FieldError>{errors.asset_id}</FieldError>
            </label>
            <label className="maintenance-field">
              <span>Defect category</span>
              <input className="maintenance-input" value={values.defect_category} onChange={(event) => setField('defect_category', event.target.value)} placeholder="e.g. TRACK_INSPECTION" />
              <FieldError>{errors.defect_category}</FieldError>
            </label>
            <label className="maintenance-field">
              <span>Severity</span>
              <select className="maintenance-input" value={values.severity} onChange={(event) => setField('severity', event.target.value)}>
                {SEVERITIES.map((severity) => <option key={severity}>{severity}</option>)}
              </select>
              <FieldError>{errors.severity}</FieldError>
            </label>
            <label className="maintenance-field">
              <span>Urgency</span>
              <select className="maintenance-input" value={values.urgency} onChange={(event) => setField('urgency', event.target.value)}>
                {URGENCIES.map((urgency) => <option key={urgency}>{urgency}</option>)}
              </select>
              <FieldError>{errors.urgency}</FieldError>
            </label>
            <label className="maintenance-field">
              <span>Duration (minutes)</span>
              <input
                className="maintenance-input"
                type="number"
                min="1"
                max="1440"
                value={values.estimated_duration_minutes}
                onChange={(event) => setField('estimated_duration_minutes', event.target.value)}
              />
              <FieldError>{errors.estimated_duration_minutes}</FieldError>
            </label>
            <label className="maintenance-field">
              <span>Reported at</span>
              <input className="maintenance-input" type="datetime-local" value={values.reported_at} onChange={(event) => setField('reported_at', event.target.value)} />
            </label>
            <label className="maintenance-field">
              <span>Due date</span>
              <input className="maintenance-input" type="datetime-local" value={values.due_at} onChange={(event) => setField('due_at', event.target.value)} />
              <FieldError>{errors.due_at}</FieldError>
            </label>
            <label className="maintenance-field">
              <span>Earliest start</span>
              <input className="maintenance-input" type="datetime-local" value={values.earliest_start_at} onChange={(event) => setField('earliest_start_at', event.target.value)} />
              <FieldError>{errors.earliest_start_at}</FieldError>
            </label>
            <label className="maintenance-field">
              <span>Latest finish</span>
              <input className="maintenance-input" type="datetime-local" value={values.latest_finish_at} onChange={(event) => setField('latest_finish_at', event.target.value)} />
              <FieldError>{errors.latest_finish_at}</FieldError>
            </label>
            <label className="maintenance-field maintenance-span-2">
              <span>Description</span>
              <textarea className="maintenance-input min-h-20" value={values.description} onChange={(event) => setField('description', event.target.value)} />
            </label>
            <MultiSelect
              label="Required skills"
              value={values.required_skills}
              options={KNOWN_SKILLS}
              onChange={(value) => setField('required_skills', value)}
              error={errors.required_skills}
            />
            <MultiSelect
              label="Required equipment"
              value={values.required_equipment}
              options={KNOWN_EQUIPMENT}
              onChange={(value) => setField('required_equipment', value)}
              error={errors.required_equipment}
            />
          </div>

          {formError && <p className="maintenance-form-error" role="alert">{formError}</p>}
          <footer className="maintenance-form-actions">
            <span className="text-xs text-rs-muted">Manual requests are saved as MANUAL_DEMO.</span>
            <div className="flex gap-2">
              <button type="button" className="maintenance-secondary-button" onClick={onClose}>Cancel</button>
              <button type="submit" className="maintenance-primary-button" disabled={busy}>
                {busy ? 'Saving…' : task ? 'Save changes' : 'Create task'}
              </button>
            </div>
          </footer>
        </form>
      </section>
    </div>
  )
}
