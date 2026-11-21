/**
 * SimulationBanner — persistent "DEMO SIMULATION — NOT LIVE RAILWAY DATA" strip.
 *
 * Required by 04_UI_UX_DESIGN_SPEC §3 and 10_ANTIGRAVITY_AGENT_GUIDE rule 8.
 * Must always be visible; never hidden or conditional.
 */
export default function SimulationBanner() {
  return (
    <div
      role="banner"
      aria-label="Simulation disclaimer"
      className="
        w-full flex items-center justify-center gap-2
        bg-rs-amber/10 border-b border-rs-amber/30
        py-1.5 px-4
        text-rs-amber text-xs font-semibold tracking-widest
        select-none shrink-0
      "
    >
      {/* Warning icon — non-colour indicator per accessibility rules */}
      <svg
        aria-hidden="true"
        xmlns="http://www.w3.org/2000/svg"
        viewBox="0 0 20 20"
        fill="currentColor"
        className="w-3.5 h-3.5 shrink-0"
      >
        <path
          fillRule="evenodd"
          d="M8.485 2.495c.673-1.167 2.357-1.167 3.03 0l6.28 10.875c.673 1.167-.17 2.625-1.516 2.625H3.72c-1.347 0-2.189-1.458-1.515-2.625L8.485 2.495zM10 5a.75.75 0 01.75.75v3.5a.75.75 0 01-1.5 0v-3.5A.75.75 0 0110 5zm0 9a1 1 0 100-2 1 1 0 000 2z"
          clipRule="evenodd"
        />
      </svg>
      <span>DEMO SIMULATION — NOT LIVE RAILWAY DATA</span>
    </div>
  )
}
