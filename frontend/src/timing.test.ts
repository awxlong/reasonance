import { describe, expect, it } from "vitest";
import { currentLine, estimateTiming, LEAD_IN, lineSyllables, syllables, TAIL } from "./timing";
import type { Lyrics } from "./types";

const lyrics: Lyrics = {
  title: "t",
  sections: [
    { tag: "Verse 1", lines: [{ sung: "Plants make food", display: "", fact_ids: [] },
                              { sung: "Photosynthesis is the way", display: "", fact_ids: [] }] },
    { tag: "Chorus", lines: [{ sung: "C O two goes in", display: "CO2 goes in", fact_ids: [] }] },
  ],
};

describe("syllables", () => {
  it.each([["cat", 1], ["water", 2], ["oxygen", 3], ["photosynthesis", 5], ["make", 1], ["chlorophyll", 3]])(
    "%s has %i", (w, n) => expect(syllables(w as string)).toBe(n));
  it("counts a line", () => expect(lineSyllables("Photosynthesis, plants make food")).toBe(8));
});

describe("estimateTiming", () => {
  const times = estimateTiming(lyrics, 100);

  it("covers every line in order inside the vocal window", () => {
    expect(times).toHaveLength(3);
    expect(times[0]!.start).toBeCloseTo(100 * LEAD_IN);
    expect(times[2]!.end).toBeCloseTo(100 * (1 - TAIL));
    for (let i = 1; i < times.length; i++) expect(times[i]!.start).toBeGreaterThanOrEqual(times[i - 1]!.end);
  });

  it("gives longer lines more time", () => {
    const d = (i: number) => times[i]!.end - times[i]!.start;
    expect(d(1)).toBeGreaterThan(d(0));
  });

  it("leaves a pause at section breaks", () => {
    expect(times[2]!.start).toBeGreaterThan(times[1]!.end);
  });

  it("finds the current line", () => {
    expect(currentLine(times, 0)).toBe(-1);
    expect(currentLine(times, times[1]!.start + 0.01)).toBe(1);
    expect(currentLine(times, 99.9)).toBe(-1);
  });

  it("returns nothing for an unknown duration", () => {
    expect(estimateTiming(lyrics, NaN)).toEqual([]);
  });
});
