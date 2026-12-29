import { relativeDay } from "./dates";
import type { ReviewPlan } from "./types";

/** Fired after anything that changes reviews (a quiz submitted), so the header count refreshes. */
export const PROGRESS_CHANGED = "reasonance-progress-changed";

/** One plain sentence about where a song is in its 1-, 3- and 7-day review schedule. */
export function reviewText(plan: ReviewPlan, now: Date = new Date()): string {
  const total = plan.steps.length;
  const n = plan.steps.findIndex((s) => s.done_at === null) + 1;
  switch (plan.state) {
    case "not_started":
      return "Take the quiz to start your review schedule.";
    case "complete":
      return `All ${total} reviews done. Well remembered!`;
    case "due": {
      const when = relativeDay(new Date(plan.next_due_at!), now);
      return when === "today" || when === "tomorrow"
        ? `Review ${n} of ${total} is due now.`
        : `Review ${n} of ${total} is due (it was due ${when}).`;
    }
    case "upcoming":
      return `Review ${n} of ${total}: ${relativeDay(new Date(plan.next_due_at!), now)}.`;
  }
}
