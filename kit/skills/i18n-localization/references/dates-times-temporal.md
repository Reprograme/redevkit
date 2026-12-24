# Dates and Times with Temporal

> Part of the `i18n-localization` skill. Read it when storing, computing, comparing or showing
> dates, times, time zones or durations.
>
> _Adapted from [Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance)
> 1.0.3 by GoogleChrome, licensed under
> [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0). Modified for REDEVKIT._

**Browser support.** Read `.redevkit/memory/tech.md` › Technical constraints. No policy
recorded: features that are Baseline Widely available need no fallback; anything newer ships
with the fallback this reference gives. A recorded policy (for example `Baseline 2024`,
`Safari 17.4+`, `no polyfills`) wins. Recording or changing the policy is a memory save, not
your call as a subagent: return it as a question. Support labels are as of 2026-12.

## When Temporal is allowed

`Temporal` is Newly available. Use it without a polyfill only when the recorded policy targets
engines that ship it (for example `Baseline 2026`). Under any other policy, the default included,
use it only when `plan.md` or `tasks.md` lists a polyfill package (installed with the project's
package manager at a pinned version, never from a CDN). Server code follows the Node version in
`engines` (native from Node 26), detected the same way.

```js
let TemporalIntl = Intl; // formats Temporal objects
if (typeof globalThis.Temporal === "undefined") {
  const polyfill = await import("temporal-polyfill"); // the listed package
  globalThis.Temporal = polyfill.Temporal; // not set by the package
  TemporalIntl = polyfill.Intl; // the native Intl.DateTimeFormat throws on polyfilled objects
}
```

Format a Temporal object with its `toLocaleString()` or `TemporalIntl.DateTimeFormat`, never the
global `Intl.DateTimeFormat` (it throws `TypeError` on polyfilled objects). Exception: every
`DateTimeFormat` rejects a `ZonedDateTime`. Use its `toLocaleString()`, or, for a shared
formatter, set `timeZone: zdt.timeZoneId` and pass `zdt.toInstant()`. `temporal-polyfill`
covers only the ISO and Gregorian calendars: other calendars need `temporal-polyfill/full`.

Never patch `Date.prototype`. Without native support or a listed polyfill, keep `Date` +
`Intl`, return the polyfill as a recommendation and state the limits: milliseconds only, math
only in UTC or the system zone, Gregorian only, date-only strings parsed as UTC midnight (the
day before, west of UTC). Keep calendar dates as `YYYY-MM-DD` strings and format them with
`timeZone: "UTC"`, never the user's zone. Keep instants as ISO with `Z` and format them with the
user's or the event's `timeZone`. Both use `Intl.DateTimeFormat`.

## Pick the type

| Data | Type | Not |
| --- | --- | --- |
| Point on the timeline (log, audit, `createdAt`) | `Instant` | `PlainDateTime` |
| Event in a place (meeting in a city, local-midnight renewal) | `ZonedDateTime` | `PlainDateTime` (no zone, no DST) |
| Calendar date (birthday, due date) | `PlainDate` | `Date` (shifts a day by zone) |
| Wall-clock time (daily 09:00 alarm, opening hours) | `PlainTime` | |
| Date and time with no zone (floating schedule) | `PlainDateTime` | |
| Annual date (anniversary, fixed holiday) | `PlainMonthDay` | |
| Card expiry, billing month | `PlainYearMonth` | a placeholder day |
| Elapsed or remaining time | `Duration` | a number of milliseconds |

## Rules for every type

- Immutable: `add`, `with`, `round`, `withTimeZone` return new objects (safe in UI state).
- Time zones by IANA name (`America/Sao_Paulo`), never a fixed offset ("UTC-3").
- Machines get `toString()`/`toJSON()` (ISO 8601; `Instant` always ends in `Z`). Never build an
  ISO string by template literal: chain `Temporal.PlainDate.from(d).toPlainDateTime(t)`.
  Never slice strings: `zdt.toPlainTime().toString({ smallestUnit: "minute" })` gives `HH:MM`.
- People get `toLocaleString(locale, options)` in the user's locale (this skill's `Intl`
  rules), never concatenated fields.
- Read `.year`, `.month`, `.day` directly, never via `formatToParts()`.
- Compare with the type's `compare(a, b)` or `a.equals(b)`, never strings. Sort with
  `toSorted(Temporal.Instant.compare)` or the type's `compare`, never `[...a].sort()` without a
  comparator: `events.toSorted((a, b) => Temporal.Instant.compare(a.at, b.at))`.

## Time zones and DST

- Build zoned values from parts, with `disambiguation`: `"compatible"` (default) shifts a gap
  time forward and takes the earlier overlap time; `"reject"` throws a `RangeError` so the user
  can choose.
- `withTimeZone()` shows the same instant elsewhere; pass the event's zone to
  `Temporal.Now.zonedDateTimeISO(tz)` when it is not the system's.

```js
const local = Temporal.PlainDate.from("2025-03-09").toPlainDateTime("02:30");
try {
  local.toZonedDateTime("America/New_York", { disambiguation: "reject" });
} catch (err) {
  if (err instanceof RangeError) warnUser(); // 02:30 does not exist that night
}
const start = local.toZonedDateTime("America/New_York"); // 03:30 EDT
const inTokyo = start.withTimeZone("Asia/Tokyo");
```

## Durations

- `now.since(start, opts)` and `now.until(end, opts)`. Differences of `ZonedDateTime` default to
  `largestUnit: "hour"` (`PT720H`): pass `"day"`, `"month"` or `"year"`, and `smallestUnit:
  "minute"` to drop seconds.
- `Temporal.Duration.from({ minutes: 90 }).round({ largestUnit: "hour" })`. Rounding or
  `Temporal.Duration.compare()` with years, months, weeks or across DST needs `relativeTo` (a
  `PlainDate` or `ZonedDateTime`).
- Expired: `duration.sign < 0` or `ZonedDateTime.compare()`.
- Show with `duration.toLocaleString(locale, { style })` (`"long"`, `"short"`, `"narrow"`,
  `"digital"`), backed by `Intl.DurationFormat` (Newly available). Without it, format each
  non-zero unit with `Intl.NumberFormat` (`style: "unit"`) and join with `Intl.ListFormat`.
  Serialize with `toString()` (`PT1H30M`).
- Never collapse a span to one number for display: `total("nanoseconds")` passes
  `Number.MAX_SAFE_INTEGER` after about 104 days.

## Plain dates and recurrence

- `add({ months: 1 })` clamps by default (`overflow: "constrain"`: Jan 31 becomes Feb 28 or
  29); `overflow: "reject"` throws a `RangeError`.
- `PlainMonthDay` has no arithmetic: `toPlainDate({ year })` first (leap years).
- Pass `calendar: "iso8601"` when building `PlainMonthDay` or `PlainYearMonth` from fields.
- APIs that need a `Date`: `new Date(zdt.epochMilliseconds)`; back with
  `Temporal.Instant.fromEpochMilliseconds(d.getTime()).toZonedDateTimeISO(tz).toPlainDate()`.
  Record the zone this uses in `data-model.md`.

## High-precision timestamps

- Parse the source's timestamp with `Temporal.Instant.from(iso)`: `new Date()` and
  `Date.parse()` truncate to milliseconds, so events collide.
- Keep the source's value: browsers clamp `Temporal.Now.instant()` to milli- or microseconds.
  Local sub-millisecond intervals use `performance.now()`.
- Gaps are `curr.since(prev)`; local display is `instant.toZonedDateTimeISO(tz)`.

## Non-Gregorian calendars

- Check support with `Intl.supportedValuesOf("calendar").includes(id)` inside `try`/`catch`;
  fall back to ISO and tell the user (check `date.calendarId`).
- `date.withCalendar("hebrew")`; identify months by `monthCode`, since leap months shift `month`
  (Hebrew, Chinese); loop `1..monthsInYear`; the last month is `month === monthsInYear`;
  `inLeapYear` may mean a whole extra month; compare with `Temporal.PlainDate.compare()`.
- Format with a `-u-ca-<id>` locale that matches the date's calendar (a non-ISO date formatted
  in a different calendar throws `RangeError`) and `era` for era calendars (Japanese, Buddhist).
- Observation-based Islamic variants are approximations: confirm religious dates with
  experts.

## States to test

DST gap and overlap in each target zone; Jan 31 plus one month; Feb 29; a date-only value
viewed east and west of UTC; unsupported calendar; and the path without native `Temporal`.
