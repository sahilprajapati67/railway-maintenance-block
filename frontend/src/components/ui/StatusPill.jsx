const palettes = {
  success: 'success', warning: 'warning', danger: 'danger', error: 'danger', info: 'info',
  running: 'success', open: 'warning', resolved: 'success', dismissed: 'muted',
  completed: 'success', cancelled: 'muted', scheduled: 'info', in_progress: 'info',
  critical: 'danger', high: 'warning', medium: 'warning', low: 'success',
}

// Use for a readable status label; the dot reinforces the text and never replaces it.
export default function StatusPill({ status, children, label, className = '' }) {
  const candidate = label ?? children ?? status
  const text = candidate === undefined || candidate === null || candidate === '' ? 'Unknown' : candidate
  const tone = palettes[String(status ?? text).toLowerCase()] ?? 'muted'
  return <span className={`status-pill tone-${tone} ${className}`.trim()}><span className="status-pill-dot" aria-hidden="true" />{text}</span>
}
