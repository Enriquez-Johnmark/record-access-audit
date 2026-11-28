import { cn } from "@/lib/utils"

/** The app's name beside a mark: a record page under a magnifying glass,
 *  on an evidence tag's yellow. */
export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("flex items-center gap-2.5 font-semibold tracking-tight", className)}>
      <svg viewBox="0 0 32 32" aria-hidden="true" className="size-6">
        <rect width="32" height="32" rx="6" className="fill-tag" />
        <path
          d="M9 7.5h9l4 4v6M9 7.5v17h8M12 13h6M12 17h4"
          fill="none"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="stroke-shell"
        />
        <circle cx="21.5" cy="21.5" r="3.5" fill="none" strokeWidth="2" className="stroke-shell" />
        <path d="m24 24 2.5 2.5" strokeWidth="2" strokeLinecap="round" className="stroke-shell" />
      </svg>
      Record Access Audit
    </span>
  )
}
