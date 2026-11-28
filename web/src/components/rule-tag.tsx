import { Badge } from "@/components/ui/badge"
import { ruleLabel } from "@/lib/labels"
import { cn } from "@/lib/utils"

/** A rule that fired, as a small square-cornered tag in words. */
export function RuleTag({ code, className }: { code: string; className?: string }) {
  return (
    <Badge
      variant="outline"
      className={cn("rounded-sm border-border bg-secondary text-secondary-foreground", className)}
    >
      {ruleLabel(code)}
    </Badge>
  )
}
