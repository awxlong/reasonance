import type { Lyrics, LyricLine } from "../types";

interface Props {
  lyrics: Lyrics;
  onChange: (lyrics: Lyrics) => void;
}

/** Each line is edited as read; when the sung form differs (formulas, numbers) both are shown. */
export default function LyricsEditor({ lyrics, onChange }: Props) {
  const setLine = (si: number, li: number, patch: Partial<LyricLine>) =>
    onChange({
      ...lyrics,
      sections: lyrics.sections.map((s, i) =>
        i !== si ? s : { ...s, lines: s.lines.map((l, j) => (j === li ? { ...l, ...patch } : l)) },
      ),
    });

  return (
    <div>
      <label htmlFor="song-title">Song title</label>
      <input id="song-title" type="text" value={lyrics.title} onChange={(e) => onChange({ ...lyrics, title: e.target.value })} />
      {lyrics.sections.map((s, si) => (
        <div key={si}>
          <div className="section-tag" id={`sec-${si}`}>{s.tag}</div>
          {s.lines.map((l, li) => {
            const same = l.sung === l.display;
            const id = `line-${si}-${li}`;
            return (
              <div key={li} style={{ marginBottom: "0.4rem" }}>
                <div className="line-edit">
                  <label className="visually-hidden" htmlFor={id}>{s.tag}, line {li + 1}</label>
                  <input id={id} type="text" value={l.display}
                    onChange={(e) => setLine(si, li, same ? { display: e.target.value, sung: e.target.value } : { display: e.target.value })} />
                  <span className="facts-of" title="Facts this line teaches">{l.fact_ids.join(", ") || "hook"}</span>
                </div>
                {!same && (
                  <div className="line-edit small">
                    <label htmlFor={`${id}-sung`} className="muted" style={{ fontWeight: 500, margin: 0 }}>
                      Sung as
                      <input id={`${id}-sung`} type="text" value={l.sung} style={{ minHeight: 40, marginTop: 2 }}
                        onChange={(e) => setLine(si, li, { sung: e.target.value })} />
                    </label>
                    <span />
                  </div>
                )}
              </div>
            );
          })}
        </div>
      ))}
      <p className="small muted" style={{ marginTop: "0.8rem" }}>
        Repeated choruses are sung as written, so edit each copy. Write numbers and formulas in “Sung as” the way they should sound, for example “C O two”.
      </p>
    </div>
  );
}
