import type { ReactNode } from "react"

import { Logo } from "@/components/logo"
import { cn } from "@/lib/utils"

/** A centred column under the logo, on the shell's graphite: the login pages.
 *  A `wide` one holds the demo's form and its accounts. */
export function CenteredLayout({
  children,
  width = "narrow",
}: {
  children: ReactNode
  width?: "narrow" | "wide"
}) {
  return (
    <div className="flex min-h-svh flex-col items-center justify-center gap-6 bg-shell px-4 py-10 text-shell-foreground">
      <Logo className="text-lg" />
      <main className={cn("w-full", width === "wide" ? "max-w-[27rem]" : "max-w-sm")}>
        {children}
      </main>
    </div>
  )
}
