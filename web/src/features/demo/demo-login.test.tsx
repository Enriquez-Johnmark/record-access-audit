import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"

import type { DemoStatus } from "@/api/types"
import { DemoLogin } from "@/features/demo/demo-login"

const status = {
  accounts: [
    {
      account: "privacy-officer",
      name: "Alex Example",
      role: "Privacy officer",
      email: "privacy@clinic.example.test",
    },
    {
      account: "administrator",
      name: "Example Administrator",
      role: "Administrator",
      email: "admin@clinic.example.test",
    },
    {
      account: "patient",
      name: "Aaron Quintero",
      role: "Patient",
      email: "aaron.quintero.p289@example.test",
    },
  ],
  password: "made-up-data",
} as DemoStatus

function renderLogin() {
  const fetch = vi.fn<typeof globalThis.fetch>()
  vi.stubGlobal("fetch", fetch)
  render(
    <QueryClientProvider client={new QueryClient()}>
      <DemoLogin status={status} />
    </QueryClientProvider>
  )
  return fetch
}

afterEach(() => vi.unstubAllGlobals())

describe("k2 the demo's login page", () => {
  it("k2 shows each demo account with its email and the demo password", () => {
    renderLogin()
    const officer = screen.getByRole("button", {
      name: "Use Alex Example's account (privacy officer)",
    })
    expect(officer).toHaveAccessibleDescription("privacy@clinic.example.test Password made-up-data")
    expect(
      screen.getByRole("button", { name: "Use Aaron Quintero's account (patient)" })
    ).toBeVisible()
  })

  it("k2 choosing an account fills the form and moves to Log in, without logging in", async () => {
    const fetch = renderLogin()
    const user = userEvent.setup()
    await user.click(
      screen.getByRole("button", { name: "Use Example Administrator's account (administrator)" })
    )
    expect(screen.getByLabelText("Email")).toHaveValue("admin@clinic.example.test")
    expect(screen.getByLabelText("Password")).toHaveValue("made-up-data")
    expect(screen.getByRole("button", { name: "Log in" })).toHaveFocus()
    expect(
      screen.getByText("Example Administrator's email and password are filled in.")
    ).toBeInTheDocument()
    expect(screen.getByText("Filled in")).toBeInTheDocument()
    expect(fetch).not.toHaveBeenCalled()
  })

  it("k9 a pair the API refuses says so", async () => {
    const fetch = renderLogin()
    fetch.mockResolvedValue(
      Response.json(
        { detail: "That email and password don't match a demo account." },
        { status: 401 }
      )
    )
    const user = userEvent.setup()
    await user.type(screen.getByLabelText("Email"), "privacy@clinic.example.test")
    await user.type(screen.getByLabelText("Password"), "a guess")
    await user.click(screen.getByRole("button", { name: "Log in" }))
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "That email and password don't match a demo account."
    )
    expect(fetch).toHaveBeenCalledWith(
      "/api/demo/login",
      expect.objectContaining({ method: "POST" })
    )
  })
})
