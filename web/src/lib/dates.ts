// Dates come from the API; the app only formats them, in the clinic's time
// zone with its abbreviation, so they match the facts (which code writes in
// clinic time) whoever reads them.

const CLINIC_TIME_ZONE = "America/Chicago"

const dateTimeFormat = new Intl.DateTimeFormat("en-US", {
  weekday: "short",
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "numeric",
  minute: "2-digit",
  timeZone: CLINIC_TIME_ZONE,
  timeZoneName: "short",
})

/** An RFC 3339 moment → "Tue, Nov 10, 2026, 9:00 AM". */
export function formatDateTime(moment: string) {
  return dateTimeFormat.format(new Date(moment))
}

const dateFormat = new Intl.DateTimeFormat("en-US", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
})

/** A calendar date, "2026-12-09" → "Dec 9, 2026", the same everywhere. */
export function formatDate(day: string) {
  return dateFormat.format(new Date(`${day}T00:00:00Z`))
}

const timeFormat = new Intl.DateTimeFormat("en-US", {
  hour: "numeric",
  minute: "2-digit",
  timeZone: CLINIC_TIME_ZONE,
  timeZoneName: "short",
})

/** An RFC 3339 moment → "4:27 PM CST", in the clinic's time zone like every other time. */
export function formatTime(moment: string) {
  return timeFormat.format(new Date(moment))
}
