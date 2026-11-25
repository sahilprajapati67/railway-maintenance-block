import { useEffect, useRef } from 'react'

export function Badge({ children, tone = 'muted', className = '' }) {
  return <span className={`ui-badge tone-${tone} ${className}`.trim()}>{children}</span>
}

export function Card({ children, title, className = '', ...props }) {
  return <section className={`ui-card ${className}`.trim()} {...props}>{title && <h2 className="ui-card-title">{title}</h2>}{children}</section>
}

export function Button({ children, variant = 'primary', className = '', type = 'button', ...props }) {
  return <button type={type} className={`ui-button variant-${variant} ${className}`.trim()} {...props}>{children}</button>
}

export function Table({ children, className = '', ...props }) {
  return <div className="ui-table-scroll"><table className={`ui-table ${className}`.trim()} {...props}>{children}</table></div>
}

export function Tabs({ tabs, value, onChange, label = 'Sections', className = '' }) {
  return <div className={`ui-tabs ${className}`.trim()} role="tablist" aria-label={label}>{tabs.map((tab) => {
    const key = typeof tab === 'string' ? tab : tab.value
    const text = typeof tab === 'string' ? tab : tab.label
    return <button type="button" key={key} role="tab" aria-selected={value === key} className={value === key ? 'is-selected' : ''} onClick={() => onChange?.(key)}>{text}</button>
  })}</div>
}

function Overlay({ open, onClose, title, children, kind }) {
  const panelRef = useRef(null)
  const previousFocusRef = useRef(null)
  const closeRef = useRef(onClose)
  closeRef.current = onClose
  useEffect(() => {
    if (!open) return undefined
    previousFocusRef.current = document.activeElement
    const panel = panelRef.current
    panel?.querySelector('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')?.focus()
    function onKeyDown(event) {
      if (event.key === 'Escape') closeRef.current?.()
      if (event.key !== 'Tab') return
      const focusable = panel?.querySelectorAll('button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])')
      if (!focusable?.length) return
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus() }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
    }
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      previousFocusRef.current?.focus?.()
    }
  }, [open])
  if (!open) return null
  return <div className={`ui-overlay ${kind}`}><button className="ui-overlay-backdrop" type="button" aria-label={`Close ${title ?? kind}`} onClick={onClose} /><section ref={panelRef} className="ui-overlay-panel" role="dialog" aria-modal="true" aria-label={title}><header><h2>{title}</h2><button type="button" aria-label={`Close ${title ?? kind}`} onClick={onClose}>×</button></header>{children}</section></div>
}

export function Modal(props) { return <Overlay {...props} kind="ui-modal" /> }
export function Drawer(props) { return <Overlay {...props} kind="ui-drawer" /> }
