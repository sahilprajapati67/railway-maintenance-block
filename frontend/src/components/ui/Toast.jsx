// Use for brief, non-blocking feedback; pass a message through the live region.
export default function Toast({ message, children, tone = 'info', onDismiss, className = '' }) {
  const content = message ?? children
  if (!content) return null
  return <div className={`toast tone-${tone} ${className}`.trim()} role="status" aria-live="polite"><span>{content}</span>{onDismiss && <button type="button" onClick={onDismiss} aria-label="Dismiss notification">×</button>}</div>
}
