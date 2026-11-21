export const SEVERITIES = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
export const URGENCIES = ['ROUTINE', 'SOON', 'URGENT', 'IMMEDIATE']
export const KNOWN_SKILLS = [
  'TRACK_INSPECTION',
  'TRACK_MAINTENANCE',
  'TRACK_TAMPING',
  'RAIL_WELDING',
  'BALLAST_TAMPING',
  'OHE_MAINTENANCE',
  'OHE_ISOLATION',
  'CANTILEVER_ADJUST',
  'SIGNAL_MAINTENANCE',
  'POINT_MACHINE_OVERHAUL',
  'AXLE_COUNTER_TEST',
  'BRIDGE_MAINTENANCE',
  'TRACK_CIRCUIT_MAINTENANCE',
  'STANDARD_TOOLKIT',
]
export const KNOWN_EQUIPMENT = [
  'STANDARD_TOOLKIT',
  'INSPECTION_KIT',
  'BALLAST_TAMPING_MACHINE',
  'TAMPING_MACHINE',
  'WELDING_KIT',
  'OHE_TOWER_WAGON',
  'INSULATOR_POWER_WASHER',
  'TEST_INSTRUMENT',
]

export const VALID_NEXT_STATUSES = {
  OPEN: ['ASSESSED', 'CANCELLED'],
  ASSESSED: ['IN_PROGRESS', 'CANCELLED'],
  IN_PROGRESS: ['COMPLETED', 'CANCELLED'],
  COMPLETED: [],
  CANCELLED: [],
  SCHEDULED: [],
}

export function canWriteMaintenance(user, task) {
  if (!user || user.role === 'REVIEWER') return false
  if (user.role === 'PLANNER' || user.role === 'ADMIN') return true
  return user.role === 'DEPARTMENT_COORDINATOR'
    && Boolean(user.department_id)
    && user.department_id === task?.department_id
}

export function validateMaintenanceForm(values) {
  const errors = {}
  const reportedAt = values.reported_at ? new Date(values.reported_at) : new Date()
  const dueAt = values.due_at ? new Date(values.due_at) : null
  const earliest = values.earliest_start_at ? new Date(values.earliest_start_at) : null
  const latest = values.latest_finish_at ? new Date(values.latest_finish_at) : null

  if (!values.title.trim()) errors.title = 'Enter a task title.'
  if (!values.department_id) errors.department_id = 'Choose a department.'
  if (!values.section_id) errors.section_id = 'Choose a section.'
  if (!values.asset_id) errors.asset_id = 'Choose an asset in the selected section.'
  if (!values.defect_category.trim()) errors.defect_category = 'Enter the defect category.'
  if (!SEVERITIES.includes(values.severity)) errors.severity = 'Choose a valid severity.'
  if (!URGENCIES.includes(values.urgency)) errors.urgency = 'Choose a valid urgency.'

  const duration = Number(values.estimated_duration_minutes)
  if (!Number.isInteger(duration) || duration < 1 || duration > 1440) {
    errors.estimated_duration_minutes = 'Duration must be between 1 and 1440 minutes.'
  }
  if (dueAt && (!Number.isFinite(dueAt.getTime()) || dueAt <= reportedAt)) {
    errors.due_at = 'Due date must be after the reported date.'
  }
  if (earliest && latest && earliest >= latest) {
    errors.earliest_start_at = 'Earliest start must be before latest finish.'
    errors.latest_finish_at = 'Latest finish must be after earliest start.'
  }
  if ((values.required_skills ?? []).some((skill) => !KNOWN_SKILLS.includes(skill))) {
    errors.required_skills = 'Choose only known skills.'
  }
  if ((values.required_equipment ?? []).some((item) => !KNOWN_EQUIPMENT.includes(item))) {
    errors.required_equipment = 'Choose only known equipment.'
  }
  return errors
}

export function serverFieldErrors(error) {
  const errors = {}
  const details = Array.isArray(error?.details) ? error.details : []
  details.forEach((detail) => {
    const field = Array.isArray(detail.loc) ? detail.loc.at(-1) : null
    if (field) errors[field] = detail.msg ?? 'Invalid value.'
  })

  const message = error?.message ?? ''
  const matches = [
    ['estimated_duration_minutes', /duration/i],
    ['severity', /severity/i],
    ['urgency', /urgency/i],
    ['due_at', /due_at|due date/i],
    ['earliest_start_at', /earliest_start_at|latest_finish_at/i],
    ['required_skills', /required_skills|skill/i],
    ['required_equipment', /required_equipment|equipment/i],
    ['asset_id', /asset/i],
    ['section_id', /section/i],
    ['department_id', /department/i],
  ]
  matches.forEach(([field, pattern]) => {
    if (pattern.test(message)) errors[field] = message
  })
  return errors
}

export function taskPayload(values) {
  const toIso = (value) => value ? new Date(value).toISOString() : null
  return {
    title: values.title.trim(),
    description: values.description.trim() || null,
    department_id: values.department_id,
    section_id: values.section_id,
    asset_id: values.asset_id,
    defect_category: values.defect_category.trim(),
    severity: values.severity,
    urgency: values.urgency,
    estimated_duration_minutes: Number(values.estimated_duration_minutes),
    reported_at: toIso(values.reported_at),
    due_at: toIso(values.due_at),
    required_skills: values.required_skills,
    required_equipment: values.required_equipment,
    earliest_start_at: toIso(values.earliest_start_at),
    latest_finish_at: toIso(values.latest_finish_at),
  }
}
