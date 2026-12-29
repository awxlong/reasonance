import { describe, expect, it } from "vitest";
import { reviewText } from "./review";
import type { ReviewPlan } from "./types";

const now = new Date(2026, 0, 5, 18, 0);
const at = (d: number) => new Date(2026, 0, 5 + d, 18, 0).toISOString();
const plan = (state: ReviewPlan["state"], done: number, nextDay: number | null): ReviewPlan => ({
  state,
  steps: [1, 3, 7].map((days, i) => ({ days, due_at: at(days), done_at: i < done ? at(days) : null })),
  next_due_at: nextDay === null ? null : at(nextDay),
});

describe("review wording", () => {
  it("before any quiz", () => expect(reviewText({ state: "not_started", steps: [], next_due_at: null }, now)).toMatch(/Take the quiz/));
  it("upcoming", () => expect(reviewText(plan("upcoming", 0, 1), now)).toBe("Review 1 of 3: tomorrow."));
  it("due", () => expect(reviewText(plan("due", 1, 0), now)).toBe("Review 2 of 3 is due now."));
  it("overdue", () => expect(reviewText(plan("due", 1, -2), now)).toBe("Review 2 of 3 is due (it was due 2 days ago)."));
  it("complete", () => expect(reviewText(plan("complete", 3, null), now)).toBe("All 3 reviews done. Well remembered!"));
});
