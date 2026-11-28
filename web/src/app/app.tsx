import { RouterProvider } from "react-router/dom"

import { Providers } from "@/app/providers"
import { router } from "@/app/router"
import { DemoBanner } from "@/features/demo/demo-banner"

export function App() {
  return (
    <Providers>
      <DemoBanner />
      <RouterProvider router={router} />
    </Providers>
  )
}
