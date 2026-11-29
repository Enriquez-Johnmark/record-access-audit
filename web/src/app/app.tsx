import { useSyncExternalStore } from "react"
import { RouterProvider } from "react-router/dom"

import { Providers } from "@/app/providers"
import { router } from "@/app/router"
import { DemoBanner } from "@/features/demo/demo-banner"

export function App() {
  return (
    <Providers>
      <Banner />
      <RouterProvider router={router} />
    </Providers>
  )
}

/** The demo banner, on every page but the login page, which says itself
 *  that its accounts are made up. */
function Banner() {
  const path = useSyncExternalStore(router.subscribe, () => router.state.location.pathname)
  return path === "/login" ? null : <DemoBanner />
}
