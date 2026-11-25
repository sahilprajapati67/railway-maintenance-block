// Use beside records to show their provenance type verbatim.
export default function DataBadge({ type, children, className = '' }) {
  const value = type ?? children ?? 'DERIVED'
  return <span className={`data-badge provenance-${String(value).toLowerCase()} ${className}`.trim()}>{value}</span>
}
