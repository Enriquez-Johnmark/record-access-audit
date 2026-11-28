import { Badge } from "@/components/ui/badge"
import { ruleLabel } from "@/lib/labels"

/** A rule that fired, as a small square-cornered tag in words. */
export function RuleTag({ code }: { code: string }) {
  return (
    <Badge
      variant="outline"
      className="rounded-sm border-border bg-secondary text-secondary-foreground"
    >
      {ruleLabel(code)}
    </Badge>
  )
}
