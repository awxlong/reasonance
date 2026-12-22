import type { Lyrics } from "../types";

/** Read-only lyrics. `now` is the flat index of the line to highlight, or -1. */
export default function LyricsView({ lyrics, now = -1 }: { lyrics: Lyrics; now?: number }) {
  let flat = -1;
  return (
    <div>
      <div className="lyrics-title">{lyrics.title}</div>
      {lyrics.sections.map((s, si) => (
        <div key={si}>
          <div className="section-tag">{s.tag}</div>
          {s.lines.map((l, li) => {
            flat += 1;
            const isNow = flat === now;
            return (
              <div key={li} className={`lyric-line ${isNow ? "now" : ""}`} aria-current={isNow ? "true" : undefined}>
                {isNow && <span className="visually-hidden">Now singing: </span>}
                {l.display}
              </div>
            );
          })}
        </div>
      ))}
    </div>
  );
}
