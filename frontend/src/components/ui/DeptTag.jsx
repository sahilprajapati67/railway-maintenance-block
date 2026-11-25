const departments = { ENG: 'eng', TRD: 'trd', SNT: 'snt' }

// Use for department labels; the code remains visible alongside its color.
export default function DeptTag({ department, code, children, className = '' }) {
  const value = code ?? department ?? children ?? '—'
  const normalized = String(value).toUpperCase()
  return <span className={`dept-tag dept-${departments[normalized] ?? 'other'} ${className}`.trim()}>{normalized}</span>
}
