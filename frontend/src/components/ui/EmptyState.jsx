/**
 * EmptyState — reusable honest empty state component.
 *
 * Used by all placeholder pages in Milestone 0 to avoid showing fake data
 * (10_ANTIGRAVITY_AGENT_GUIDE rule: never hardcode fake data in components).
 *
 * Props:
 *   title        {string}    Required. Short heading.
 *   description  {string}    Optional. Supporting text.
 *   milestone    {string}    Optional. "Available in Milestone N."
 *   icon         {ReactNode} Optional. Icon element (defaults to inbox icon).
 */
export default function EmptyState({ title, description, milestone, icon }) {
  return (
    <div
      role="status"
      aria-label={title}
      className="
        flex flex-col items-center justify-center
        min-h-[280px] text-center
        rounded-lg border border-dashed border-rs-border
        bg-rs-surface px-8 py-12
      "
    >
      {/* Icon */}
      <div className="mb-4 text-rs-border">
        {icon ?? (
          <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor" className="w-12 h-12" aria-hidden="true">
            <path d="M3.375 3C2.339 3 1.5 3.84 1.5 4.875v.75c0 1.036.84 1.875 1.875 1.875h17.25c1.035 0 1.875-.84 1.875-1.875v-.75C22.5 3.839 21.66 3 20.625 3H3.375z" />
            <path fillRule="evenodd" d="M3.087 9l.54 9.176A3 3 0 006.62 21h10.757a3 3 0 002.995-2.824L20.913 9H3.087zm6.163 3.75A.75.75 0 0110 12h4a.75.75 0 010 1.5h-4a.75.75 0 01-.75-.75z" clipRule="evenodd" />
          </svg>
        )}
      </div>

      {/* Heading */}
      <h3 className="text-rs-text font-medium text-base">{title}</h3>

      {/* Description */}
      {description && (
        <p className="mt-2 text-rs-muted text-sm max-w-sm">{description}</p>
      )}

      {/* Milestone tag */}
      {milestone && (
        <span className="
          mt-4 inline-flex items-center px-2.5 py-0.5 rounded-full
          text-xs font-medium bg-rs-elevated text-rs-muted border border-rs-border
        ">
          {milestone}
        </span>
      )}
    </div>
  )
}
