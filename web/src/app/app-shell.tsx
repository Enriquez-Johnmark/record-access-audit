import { useMutation } from "@tanstack/react-query"
import { Navigate, NavLink, Outlet, useLocation } from "react-router"

import { api, ApiError } from "@/api/client"
import { useMe } from "@/app/queries"
import { Logo } from "@/components/logo"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

type NavItem = { to: string; label: string }

const cases: NavItem = { to: "/", label: "Cases" }
const run: NavItem = { to: "/", label: "Access log" }
const rules: NavItem = { to: "/rules", label: "Rules" }
const activity: NavItem = { to: "/activity", label: "Activity" }

/** The privacy office's frame: a graphite band across the top (the product,
 *  then the clinic and who is logged in), the places as tabs along its foot,
 *  the current one white and joined to the white page below like a file's
 *  tab. A patient who lands here is taken to their report. */
export function AppShell() {
  const me = useMe()
  // Only an ended session means logging in again; anything else (a deploy, a
  // dropped connection) is retried while the person stays where they are.
  if (me.error instanceof ApiError && me.error.isNotLoggedIn)
    return <Navigate to="/login" replace />
  if (me.data?.who === "patient") return <Navigate to="/report" replace />
  const user = me.data?.who === "user" ? me.data : undefined
  const items = user?.role === "administrator" ? [run, rules, activity] : [cases, rules, activity]
  return (
    <div className="flex min-h-svh flex-col">
      <header className="bg-shell text-shell-foreground">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-3 px-4 pt-3 pb-2 md:px-8">
          <Logo />
          <Account who={user ? `${user.name}, ${user.role}` : undefined} />
        </div>
        <nav aria-label="Places" className="mx-auto w-full max-w-6xl px-2 md:px-6">
          <ul className="flex gap-1 overflow-x-auto pt-1">
            {items.map((item) => (
              <NavItemLink key={item.to} item={item} />
            ))}
          </ul>
        </nav>
      </header>
      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 px-4 py-6 md:px-8 md:py-8">
        <Outlet />
      </main>
    </div>
  )
}

function NavItemLink({ item }: { item: NavItem }) {
  const { pathname } = useLocation()
  // A case belongs to the list it was opened from.
  const isActive =
    item.to === "/"
      ? pathname === "/" || pathname.startsWith("/cases")
      : pathname.startsWith(item.to)
  return (
    <li>
      <NavLink
        to={item.to}
        aria-current={isActive ? "page" : undefined}
        className={cn(
          "block rounded-t-md px-3 pt-2 pb-2.5 text-sm whitespace-nowrap transition-colors duration-150 outline-none focus-visible:ring-2 focus-visible:ring-tag focus-visible:ring-inset",
          isActive
            ? "bg-background font-semibold text-foreground"
            : "text-shell-muted hover:bg-shell-raised hover:text-shell-foreground"
        )}
      >
        {item.label}
      </NavLink>
    </li>
  )
}

export function Account({ who }: { who?: string }) {
  const logOut = useMutation({
    mutationFn: () => api("POST", "/api/logout"),
    onSettled: () => location.assign("/login"),
  })
  return (
    <div className="flex items-center gap-4">
      <div className="flex flex-col text-sm leading-tight sm:items-end">
        <span className="font-semibold">Example Valley Clinic (made up)</span>
        {who ? (
          <span className="text-xs text-shell-muted">{who}</span>
        ) : (
          <Skeleton className="h-3 w-24 bg-shell-raised" />
        )}
      </div>
      <Button
        variant="outline"
        size="sm"
        className="border-shell-border bg-transparent text-shell-foreground hover:bg-shell-raised hover:text-shell-foreground focus-visible:border-tag focus-visible:ring-tag/40"
        onClick={() => logOut.mutate()}
        disabled={logOut.isPending}
      >
        Log out
      </Button>
    </div>
  )
}
