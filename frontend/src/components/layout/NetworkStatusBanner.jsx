import { useHealth } from '../../hooks/useHealth.js'

export default function NetworkStatusBanner() {
  const health = useHealth()
  if (!health.isError) return null
  return (
    <div className="network-status-banner" role="status">
      <span>API offline · previously loaded page data may be stale.</span>
      <button type="button" onClick={() => health.refetch()}>Retry connection</button>
    </div>
  )
}
