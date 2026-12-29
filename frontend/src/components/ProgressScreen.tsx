import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import { shortDate } from "../dates";
import { reviewText } from "../review";
import { href } from "../route";
import type { MissedFact, Progress, SongSummary } from "../types";
import { GENRE_LABEL } from "./CreateScreen";
import ResingPanel from "./ResingPanel";

export default function ProgressScreen() {
  const [data, setData] = useState<Progress | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.progress().then(setData).catch((e) => setError(e instanceof ApiError ? e.message : String(e)));
  }, []);

  if (error) return <><h1>My progress</h1><div className="notice bad" role="alert">{error}</div></>;
  if (!data) return <><h1>My progress</h1><p aria-live="polite">Loading…</p></>;

  const titles = new Map(data.songs.map((s) => [s.id, s.title]));
  const upcoming = data.songs
    .filter((s) => s.review.state === "upcoming")
    .sort((a, b) => (a.review.next_due_at ?? "").localeCompare(b.review.next_due_at ?? ""));

  return (
    <>
      <h1>My progress</h1>
      <p className="muted">
        Reviewing a song about 1, 3 and 7 days after your first quiz helps the facts stick. A review is quick: listen once,
        then take the quiz again.
      </p>

      <section className="card" aria-labelledby="due-h">
        <h2 id="due-h">Due for review</h2>
        {data.due.length === 0 ? (
          <p style={{ margin: 0 }}>
            Nothing to review right now.
            {upcoming[0] && <> Next: <strong>{upcoming[0].title}</strong>, {reviewText(upcoming[0].review).replace(/^Review \d of \d: /, "")}</>}
          </p>
        ) : (
          <ul className="due-list">
            {data.due.map((s) => (
              <li key={s.id} className="due-item">
                <span>
                  <strong>{s.title}</strong>
                  <span className="muted small"> · {s.concept}</span>
                  <span className="block small">{reviewText(s.review)}</span>
                </span>
                <span className="row">
                  <a className="button" href={href({ screen: "song", id: s.id })}>Listen</a>
                  <a className="button primary" href={href({ screen: "quiz", id: s.id })}>Take the quiz</a>
                </span>
              </li>
            ))}
          </ul>
        )}
        <p className="small muted" style={{ margin: "0.8rem 0 0" }}>
          Reasonance runs on your computer and cannot remind you while it is closed. Open this page each day to see
          what is due.
        </p>
      </section>

      <MissedFacts missed={data.missed} />

      <section className="card" aria-labelledby="history-h">
        <h2 id="history-h">All your songs</h2>
        {data.songs.length === 0 ? (
          <p style={{ margin: 0 }}>No songs yet. <a href="#/">Make your first song</a>.</p>
        ) : (
          <ul className="history">
            {data.songs.map((s) => <HistoryItem key={s.id} s={s} parentTitle={s.parent_id ? titles.get(s.parent_id) : undefined} />)}
          </ul>
        )}
      </section>
    </>
  );
}

function MissedFacts({ missed }: { missed: MissedFact[] }) {
  const groups = new Map<string, MissedFact[]>();
  for (const m of missed) groups.set(m.song_id, [...(groups.get(m.song_id) ?? []), m]);
  return (
    <section className="card" aria-labelledby="missed-h">
      <h2 id="missed-h">Facts to practise</h2>
      {groups.size === 0 ? (
        <p style={{ margin: 0 }}>No missed facts. Every question in your latest quizzes was right.</p>
      ) : (
        <>
          <p className="muted">Facts you missed in your latest quiz for each song.</p>
          {[...groups.values()].map((group) => {
            const first = group[0]!;
            return (
              <div key={first.song_id} className="missed-group">
                <h3>
                  <a href={href({ screen: "song", id: first.song_id })}>{first.song_title}</a>
                  <span className="muted small"> · {GENRE_LABEL[first.genre].name}</span>
                </h3>
                <ul className="facts">
                  {group.map((m) => (
                    <li key={m.fact.id} className="fact">
                      <span className="fact-id" aria-hidden="true">{m.fact.id}</span>
                      <span>
                        {m.fact.statement}
                        {m.times_missed > 1 && <span className="badge">Missed {m.times_missed} times</span>}
                      </span>
                    </li>
                  ))}
                </ul>
                <ResingPanel songId={first.song_id} currentGenre={first.genre} factIds={group.map((m) => m.fact.id)}
                             idPrefix={`resing-${first.song_id}`} />
              </div>
            );
          })}
        </>
      )}
    </section>
  );
}

function HistoryItem({ s, parentTitle }: { s: SongSummary; parentTitle?: string }) {
  const scores = s.latest_blank && s.latest_understanding
    ? `Remembering ${s.latest_blank.correct}/${s.latest_blank.total} · Understanding ${s.latest_understanding.correct}/${s.latest_understanding.total}`
    : s.status === "ready" ? "No quiz taken yet" : "Not finished yet";
  return (
    <li>
      <a href={href({ screen: "song", id: s.id })}>
        <span>
          <strong>{s.title}</strong>
          <span className="muted small"> · {s.concept}</span>
          {parentTitle && <span className="badge">Re-sing of {parentTitle}</span>}
          <span className="block small">{scores}{s.attempts > 1 ? ` (latest of ${s.attempts} tries)` : ""}</span>
          {s.attempts > 0 && <span className="block small muted">{reviewText(s.review)}</span>}
        </span>
        <span className="muted small">{GENRE_LABEL[s.genre].name}, {s.level} · {shortDate(new Date(s.created_at))}</span>
      </a>
    </li>
  );
}
