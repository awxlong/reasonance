// APPROXIMATE lyric timing. ACE-Step's REST API does not return lyric timestamps, so
// v1 spreads the sung lines across the song in proportion to their syllable count.
// The singer's real timing will drift; the UI labels the highlight "approximate".
import type { Lyrics } from "./types";

/** Rough English syllable count (same heuristic as backend/app/validate.py). */
export function syllables(word: string): number {
  let w = word.toLowerCase().replace(/[^a-z]/g, "");
  if (!w) return 0;
  if (w.length <= 3) return 1;
  w = w.replace(/(?:[^laeiouy]es|[^laeiouy]ed|[^laeiouy]e)$/, "").replace(/^y/, "");
  return Math.max(1, (w.match(/[aeiouy]+/g) ?? []).length);
}

export function lineSyllables(line: string): number {
  return (line.match(/[A-Za-z']+/g) ?? []).reduce((n, w) => n + syllables(w), 0);
}

export interface LineTime {
  section: number;
  line: number;
  start: number; // seconds
  end: number;
}

/** Instrumental lead-in and tail, as fractions of the song, before and after the vocals. */
export const LEAD_IN = 0.06;
export const TAIL = 0.06;
/** Extra weight for the pause at each section break, in syllables. */
const SECTION_GAP = 4;

export function estimateTiming(lyrics: Lyrics, duration: number): LineTime[] {
  if (!(duration > 0)) return [];
  const items: { section: number; line: number; weight: number; gapBefore: number }[] = [];
  lyrics.sections.forEach((s, si) =>
    s.lines.forEach((l, li) =>
      items.push({
        section: si,
        line: li,
        weight: Math.max(1, lineSyllables(l.sung)),
        gapBefore: li === 0 && si > 0 ? SECTION_GAP : 0,
      }),
    ),
  );
  const total = items.reduce((n, it) => n + it.weight + it.gapBefore, 0);
  if (total === 0) return [];
  const start = duration * LEAD_IN;
  const perUnit = (duration * (1 - LEAD_IN - TAIL)) / total;
  let t = start;
  return items.map((it) => {
    t += it.gapBefore * perUnit;
    const lt = { section: it.section, line: it.line, start: t, end: t + it.weight * perUnit };
    t = lt.end;
    return lt;
  });
}

/** Index into `times` of the line being sung at `now`, or -1 between/outside lines. */
export function currentLine(times: LineTime[], now: number): number {
  return times.findIndex((t) => now >= t.start && now < t.end);
}
