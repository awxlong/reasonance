import { useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError } from "../api";
import { useSong } from "../hooks";
import { href } from "../route";
import { currentLine, estimateTiming } from "../timing";
import { BUSY, type Fact, type Lyrics, type Song } from "../types";
import { GENRE_LABEL } from "./CreateScreen";
import FactsEditor, { AiNotice } from "./FactsEditor";
import LyricsEditor from "./LyricsEditor";
import LyricsView from "./LyricsView";
import Player from "./Player";
import StageList, { STAGE_MESSAGE } from "./StageList";

export default function SongScreen({ id, onProblem }: { id: string; onProblem: () => void }) {
  const { song, error, update } = useSong(id);

  useEffect(() => {
    if (song?.status === "failed") onProblem();
  }, [song?.status, onProblem]);

  if (error && !song) return <div className="notice bad" role="alert">{error} <a href="#/">Start again</a></div>;
  if (!song) return <p aria-live="polite">Loading…</p>;

  const busy = BUSY.includes(song.status);
  return (
    <>
      <h1>{song.lyrics?.title ?? song.concept}</h1>
      <p className="muted">
        {song.concept} · {GENRE_LABEL[song.genre].name} · {song.level}
      </p>
      {song.parent_id && (
        <p className="notice info">
          A new song for the facts you missed ({song.focus_fact_ids.join(", ")}),
          from <a href={href({ screen: "song", id: song.parent_id })}>your earlier song</a>.
        </p>
      )}

      <div className="card">
        <StageList status={song.status} failedStage={song.failed_stage} />
        <p aria-live="polite" style={{ margin: "0.9rem 0 0", fontWeight: 600 }}>
          {song.status === "failed" ? null : STAGE_MESSAGE[song.status]}
        </p>
      </div>

      {song.status === "failed" && <Failure song={song} onUpdate={update} />}
      {song.status === "ready_for_review" && <Review key={song.updated_at} song={song} onUpdate={update} />}
      {(busy || song.status === "ready" || song.status === "failed") && song.status !== "writing_facts" && (
        <Listen song={song} onUpdate={update} />
      )}
    </>
  );
}

function Failure({ song, onUpdate }: { song: Song; onUpdate: (s: Song) => void }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const retry = async () => {
    setBusy(true);
    try { onUpdate(await api.retry(song.id)); } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); }
    setBusy(false);
  };
  if (song.rejected) {
    const title = { not_real: "That doesn’t seem to be a real science idea", too_broad: "That topic is too big for one song",
      not_science: "Reasonance only does science topics" }[song.rejected];
    return (
      <div className="notice warn" role="alert">
        <strong>{title}</strong>
        <p>{song.error}</p>
        <a className="button primary" href="#/">Try another topic</a>
      </div>
    );
  }
  return (
    <div className="notice bad" role="alert">
      <strong>That didn’t work.</strong>
      <p>{song.error}</p>
      {err && <p>{err}</p>}
      <div className="row">
        <button className="primary" onClick={retry} disabled={busy}>{busy ? "Starting…" : "Try again"}</button>
        <a className="button" href="#/">Start over</a>
      </div>
    </div>
  );
}

function Review({ song, onUpdate }: { song: Song; onUpdate: (s: Song) => void }) {
  const [facts, setFacts] = useState<Fact[]>(song.facts);
  const [mainId, setMainId] = useState(song.main_fact_id ?? "");
  const [lyrics, setLyrics] = useState<Lyrics>(song.lyrics!);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const dirty = useMemo(
    () => JSON.stringify([facts, mainId, lyrics]) !== JSON.stringify([song.facts, song.main_fact_id, song.lyrics]),
    [facts, mainId, lyrics, song],
  );

  async function act(fn: () => Promise<Song>) {
    setBusy(true);
    setErr(null);
    try { onUpdate(await fn()); } catch (e) { setErr(e instanceof ApiError ? e.message : String(e)); setBusy(false); }
  }
  const save = () => api.saveSong(song.id, { facts, main_fact_id: mainId, lyrics });
  const confirmDiscard = () => !dirty || window.confirm("Throw away your changes?");

  return (
    <>
      {song.warnings.length > 0 && (
        <div className="notice warn" role="status">
          <strong>Worth a look</strong>
          <ul>{song.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
        </div>
      )}
      <div className="grid-2">
        <section className="card" aria-labelledby="facts-h">
          <h2 id="facts-h">The facts</h2>
          <AiNotice />
          <FactsEditor facts={facts} mainFactId={mainId} editable={editing}
            onChange={(f, m) => { setFacts(f); setMainId(m); }} />
        </section>
        <section className="card" aria-labelledby="lyrics-h">
          <h2 id="lyrics-h">The lyrics</h2>
          {editing ? <LyricsEditor lyrics={lyrics} onChange={setLyrics} /> : <LyricsView lyrics={lyrics} />}
        </section>
      </div>
      {err && <div className="notice bad" role="alert">{err}</div>}
      <div className="card row spread">
        <div className="row">
          {editing ? (
            <button onClick={() => act(save).then(() => setEditing(false))} disabled={busy || !dirty}>Save changes</button>
          ) : (
            <button onClick={() => setEditing(true)} disabled={busy}>Edit</button>
          )}
          <button className="quiet" disabled={busy} onClick={() => confirmDiscard() && act(() => api.regenerate(song.id, "lyrics"))}>New lyrics</button>
          <button className="quiet" disabled={busy} onClick={() => confirmDiscard() && act(() => api.regenerate(song.id, "facts"))}>New facts</button>
        </div>
        <button className="primary big" disabled={busy}
          onClick={() => act(async () => { if (dirty) await save(); return api.makeAudio(song.id); })}>
          Looks good, make my song
        </button>
      </div>
    </>
  );
}

function Listen({ song, onUpdate }: { song: Song; onUpdate: (s: Song) => void }) {
  const [time, setTime] = useState({ now: 0, duration: 0 });
  const [busy, setBusy] = useState(false);
  const onTime = useCallback((now: number, duration: number) => setTime({ now, duration }), []);
  const times = useMemo(() => (song.lyrics ? estimateTiming(song.lyrics, time.duration) : []), [song.lyrics, time.duration]);
  const now = song.audio_url ? currentLine(times, time.now) : -1;
  const last = song.quiz_results.at(-1);

  const singAgain = async () => {
    setBusy(true);
    try { onUpdate(await api.makeAudio(song.id, true)); } finally { setBusy(false); }
  };

  return (
    <div className="grid-2">
      <section className="card" aria-labelledby="listen-h">
        <h2 id="listen-h">{song.status === "ready" ? "Listen and sing along" : "Your song"}</h2>
        {song.status === "ready" && song.audio_url ? (
          <>
            <Player key={song.audio_url} src={song.audio_url} onTime={onTime} />
            <p className="small muted" style={{ marginTop: "0.8rem" }}>
              The highlighted line is an <strong>approximate</strong> guess at what is being sung. The singer can also
              mispronounce or skip words, so always read along.
            </p>
            <div className="row" style={{ marginTop: "1rem" }}>
              <a className="button primary big" href={href({ screen: "quiz", id: song.id })}>Take the quiz</a>
              <button onClick={singAgain} disabled={busy}>Sing it again</button>
            </div>
            {last && (
              <p className="small" style={{ marginTop: "1rem" }}>
                Last quiz: remembering the song {last.blank_score.correct}/{last.blank_score.total},
                understanding {last.understanding_score.correct}/{last.understanding_score.total}.
              </p>
            )}
          </>
        ) : song.status === "writing_lyrics" ? (
          <p className="muted">The lyrics will appear here as soon as they are written.</p>
        ) : (
          <p className="muted">You can read the lyrics while the music is made.</p>
        )}
        {song.audio_note && <p className="small muted">{song.audio_note}</p>}
        {song.facts.length > 0 && (
          <details style={{ marginTop: "1rem" }}>
            <summary style={{ cursor: "pointer", fontWeight: 600, minHeight: 44, display: "flex", alignItems: "center" }}>
              Show the facts
            </summary>
            <AiNotice />
            <FactsEditor facts={song.facts} mainFactId={song.main_fact_id} editable={false} />
          </details>
        )}
      </section>
      {song.lyrics && (
        <section className="card" aria-labelledby="sing-h">
          <h2 id="sing-h" className="visually-hidden">Lyrics</h2>
          <LyricsView lyrics={song.lyrics} now={now} />
        </section>
      )}
    </div>
  );
}
