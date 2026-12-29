import { describe, expect, it } from "vitest";
import { daysFrom, relativeDay } from "./dates";

const now = new Date(2026, 0, 5, 18, 0); // Mon 5 Jan, 6 pm local time

describe("review dates", () => {
  it("counts calendar days, not 24-hour blocks", () => {
    expect(daysFrom(new Date(2026, 0, 6, 9, 0), now)).toBe(1); // 15 hours later is still "tomorrow"
    expect(daysFrom(new Date(2026, 0, 5, 23, 59), now)).toBe(0);
  });
  it("words near and far days", () => {
    expect(relativeDay(new Date(2026, 0, 5, 20, 0), now)).toBe("today");
    expect(relativeDay(new Date(2026, 0, 6, 18, 0), now)).toBe("tomorrow");
    expect(relativeDay(new Date(2026, 0, 4, 18, 0), now)).toBe("yesterday");
    expect(relativeDay(new Date(2026, 0, 1, 18, 0), now)).toBe("4 days ago");
    expect(relativeDay(new Date(2026, 0, 8, 18, 0), now)).toMatch(/^in 3 days \(Thu 8 Jan\)$/);
  });
});
