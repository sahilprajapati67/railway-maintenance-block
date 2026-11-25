export default function RouteLoadingFallback() {
  return (
    <main className="route-loading" aria-label="Loading page" role="status">
      <span className="route-loading-line route-loading-title" />
      <span className="route-loading-line" />
      <span className="route-loading-line route-loading-short" />
      <span className="route-loading-card" />
      <span className="sr-only">Loading page…</span>
    </main>
  )
}
