import { expect, test, type Page } from "@playwright/test"

import { demoMode } from "./support.ts"

// The public live demo (K1–K8), against a server started with DEMO_MODE=1:
// a visitor logs in with each demo account's email and the demo password,
// filled in from its card, takes the main step of each, and resets the demo. Skipped against a server not in demo mode.
test.describe.configure({ mode: "serial" })

test.beforeAll(async () => {
  test.skip(!(await demoMode()), "the server isn't in demo mode")
})

/** Fills the login form from a demo account's card, then logs in. */
async function logInWith(page: Page, account: string) {
  await page.getByRole("button", { name: account }).click()
  await expect(page.getByLabel("Password")).not.toHaveValue("")
  await page.getByRole("button", { name: "Log in" }).click()
}

const officer = "Use Alex Example's account (privacy officer)"

test("a wrong email and password is refused, saying so", async ({ page }) => {
  await page.goto("/login")
  await page.getByLabel("Email").fill("privacy@clinic.example.test")
  await page.getByLabel("Password").fill("not-the-password")
  await page.getByRole("button", { name: "Log in" }).click()
  await expect(page.getByRole("alert")).toHaveText(
    "That email and password don't match a demo account."
  )
})

test("a visitor reads the log, decides a case, sees a patient's report and resets the demo", async ({
  page,
}) => {
  await page.goto("/login")
  // The login page leaves the banner to the pages after it.
  await expect(page.getByRole("heading", { name: "Log in" })).toBeVisible()
  await expect(page.getByText("Demo: made-up patients, made-up clinic.")).toHaveCount(0)
  await expect(page.getByLabel("Your email")).toHaveCount(0)

  // The administrator reads the rest of the log; the rules flag more cases.
  await logInWith(page, "Use Example Administrator's account (administrator)")
  await expect(page.getByRole("heading", { name: "Access log" })).toBeVisible()
  await expect(page.getByText("Demo: made-up patients, made-up clinic.")).toBeVisible()
  await expect(page.getByText("Try this")).toBeVisible()
  await page.getByRole("button", { name: "Read the log and run the rules" }).click()
  await expect(
    page.getByText(/new entries read; \d+ new cases flagged|Nothing new in the log/)
  ).toBeVisible({ timeout: 90_000 })
  await page.getByRole("button", { name: "Log out" }).click()

  // The privacy officer opens the heaviest case, with Claude's checked summary, and decides it.
  await logInWith(page, officer)
  await expect(page.getByRole("heading", { name: "Cases" })).toBeVisible()
  await expect(page.getByText(/Open the case at the top/)).toBeVisible()
  await page.locator("tbody tr a").first().click()
  await expect(page.getByRole("heading", { name: "The facts" })).toBeVisible()
  await expect(page.getByText(/passed every check/)).toBeVisible()
  await page.getByLabel("Decision").selectOption("follow-up")
  await page
    .getByLabel("Reason")
    .fill("Same home address and no care relationship; asking the nurse.")
  await page.getByRole("button", { name: "Record the decision" }).click()
  await expect(page.getByText("Needs follow-up").first()).toBeVisible()
  await page.getByRole("button", { name: "Log out" }).click()

  // The made-up patient sees who opened his chart, by role and department.
  await logInWith(page, "Use Aaron Quintero's account (patient)")
  await expect(page.getByRole("heading", { name: "Who looked at your record" })).toBeVisible()
  await expect(page.locator("tbody tr")).toHaveCount(3)
  await expect(page.locator("table")).not.toContainText("Rosa")

  // Reset demo: everyone is logged out, and the decision is gone with the old database.
  await page.getByRole("button", { name: "Reset demo" }).click()
  await page.getByRole("alertdialog").getByRole("button", { name: "Reset demo" }).click()
  await expect(page.getByRole("button", { name: officer })).toBeVisible({ timeout: 90_000 })
  await logInWith(page, officer)
  await expect(page.getByRole("tab", { name: "Decided (0)" })).toBeVisible()
  await expect(page.getByRole("tab", { name: "Open (21)" })).toBeVisible()
})
