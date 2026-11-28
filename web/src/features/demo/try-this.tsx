import { LightbulbIcon } from "lucide-react"
import type { ReactNode } from "react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { useDemo } from "@/features/demo/queries"

/** The next step to try, on the first page after entering the demo; nothing outside demo mode. */
export function TryThis({ children }: { children: ReactNode }) {
  const demo = useDemo()
  if (!demo.data) return null
  return (
    <Alert>
      <LightbulbIcon />
      <AlertTitle>Try this</AlertTitle>
      <AlertDescription>{children}</AlertDescription>
    </Alert>
  )
}

/** Whether the demo's summaries are being written live today, in plain words (K4). */
export function LiveNote() {
  const demo = useDemo()
  if (!demo.data) return null
  const { on, used, limit } = demo.data.live
  return (
    <p className="text-sm text-muted-foreground">
      {!on
        ? "Live Claude is off in this demo, so every summary is Claude's recorded answer for the same facts."
        : used >= limit
          ? `Today's demo limit of ${limit} live summaries is reached, so new summaries are Claude's recorded answers for the same facts.`
          : `Claude writes new summaries live: ${used} of today's ${limit} live summaries used.`}
    </p>
  )
}
