import { describe, expect, it } from "vitest"

import { formatDate, formatTime } from "@/lib/dates"

describe("dates", () => {
  it("shows a time of day in the clinic's time zone", () => {
    expect(formatTime("2026-11-28T16:27:30Z")).toBe("10:27 AM CST")
  })

  it("shows a calendar date the same everywhere", () => {
    expect(formatDate("2026-10-27")).toBe("Oct 27, 2026")
  })
})
