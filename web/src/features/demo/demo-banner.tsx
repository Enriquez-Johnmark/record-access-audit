import { RotateCcwIcon } from "lucide-react"
import { useState } from "react"

import type { DemoStatus } from "@/api/types"
import { Alert, AlertDescription } from "@/components/ui/alert"
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import { formatDate, formatTime } from "@/lib/dates"
import { useDemo, useResetDemo } from "@/features/demo/queries"

/** On every page in demo mode: what this is, and Reset demo (K5, K6). Nothing outside demo mode. */
export function DemoBanner() {
  const demo = useDemo()
  if (!demo.data) return null
  return (
    <div
      role="region"
      aria-label="Demo"
      className="border-b border-shell-border bg-shell-raised text-shell-foreground"
    >
      <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-x-4 gap-y-1.5 px-4 py-1.5 text-sm md:px-8">
        <p>
          <span className="font-semibold">Demo: made-up patients, made-up clinic.</span>{" "}
          <span className="text-shell-muted">Try anything; Reset demo starts it again.</span>
        </p>
        <ResetDemo status={demo.data} />
      </div>
    </div>
  )
}

function ResetDemo({ status }: { status: DemoStatus }) {
  const [open, setOpen] = useState(false)
  const reset = useResetDemo()
  const coolingDown = !status.reset.possible
  return (
    <div className="flex items-center gap-3">
      {coolingDown ? (
        <span className="text-xs text-shell-muted">
          Next reset possible at {formatTime(status.reset.next_at)}
        </span>
      ) : null}
      <AlertDialog open={open} onOpenChange={(next) => !reset.isPending && setOpen(next)}>
        <Button
          variant="outline"
          size="sm"
          className="border-shell-border bg-transparent text-shell-foreground hover:bg-shell hover:text-shell-foreground focus-visible:border-tag focus-visible:ring-tag/40"
          onClick={() => setOpen(true)}
          disabled={coolingDown}
        >
          <RotateCcwIcon data-icon="inline-start" />
          Reset demo
        </Button>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Reset the demo?</AlertDialogTitle>
            <AlertDialogDescription>
              Everyone using the demo is logged out, and it starts again from the made-up clinic:
              the access log read up to {formatDate(status.log_until)}, its cases flagged and
              summarised by Claude. It takes up to a minute
              {status.reset.cooldown_minutes > 0
                ? `, and can be done once every ${status.reset.cooldown_minutes} minutes.`
                : "."}
            </AlertDialogDescription>
          </AlertDialogHeader>
          {reset.isError ? (
            <Alert variant="destructive">
              <AlertDescription>{reset.error.message}</AlertDescription>
            </Alert>
          ) : null}
          <AlertDialogFooter>
            <AlertDialogCancel disabled={reset.isPending}>Cancel</AlertDialogCancel>
            <Button onClick={() => reset.mutate()} disabled={reset.isPending}>
              {reset.isPending ? <Spinner data-icon="inline-start" /> : null}
              {reset.isPending ? "Setting up a fresh demo…" : "Reset demo"}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
