import type { ReactNode } from "react"

import { Logo } from "@/components/logo"

/** A centred column under the logo, on the shell's graphite: the login pages. */
export function CenteredLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-svh flex-col items-center justify-center gap-6 bg-shell p-4 text-shell-foreground">
      <Logo className="text-lg" />
      <div className="w-full max-w-sm">{children}</div>
    </div>
  )
}
