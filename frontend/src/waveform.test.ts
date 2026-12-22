import { describe, expect, it } from "vitest";
import { formatTime, peaks } from "./waveform";

describe("peaks", () => {
  it("takes the loudest sample per bucket and normalises", () => {
    expect(peaks(new Float32Array([0.1, -0.5, 0.25, 0.2]), 2)).toEqual([1, 0.5]);
  });
  it("handles empty input", () => expect(peaks(new Float32Array(), 10)).toEqual([]));
});

describe("formatTime", () => {
  it.each([[0, "0:00"], [5.9, "0:05"], [65, "1:05"], [NaN, "0:00"]])("%s -> %s", (s, t) => expect(formatTime(s as number)).toBe(t));
});
