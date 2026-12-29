// Friendly wording for review dates, in the learner's own time zone.

const DAY = 24 * 60 * 60 * 1000;

function startOfDay(d: Date): number {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}

/** Whole calendar days from `now` to `when` (negative in the past). */
export function daysFrom(when: Date, now: Date): number {
  return Math.round((startOfDay(when) - startOfDay(now)) / DAY);
}

/** "Tue 30 Dec" */
export function shortDate(when: Date): string {
  return when.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
}

/** "today", "tomorrow", "in 3 days (Fri 2 Jan)", "yesterday", "4 days ago". */
export function relativeDay(when: Date, now: Date = new Date()): string {
  const d = daysFrom(when, now);
  if (d === 0) return "today";
  if (d === 1) return "tomorrow";
  if (d === -1) return "yesterday";
  if (d < 0) return `${-d} days ago`;
  return `in ${d} days (${shortDate(when)})`;
}
