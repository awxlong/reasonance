import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api";
import { href } from "../route";
import { PROGRESS_CHANGED, reviewText } from "../review";
import type { QuizPublic, QuizResult, SongSummary } from "../types";
import ResingPanel from "./ResingPanel";

const LETTERS = "ABCD";
const KIND_LABEL = { blank: "Remember the song", understanding: "Use what you learned" } as const;

export default function QuizScreen({ id }: { id: string }) {
  const [quiz, setQuiz] = useState<QuizPublic | null>(null);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [index, setIndex] = useState(0);
  const [result, setResult] = useState<QuizResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const questionRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    api.getQuiz(id).then(setQuiz).catch((e) => setErr(e instanceof ApiError ? e.message : String(e)));
  }, [id]);

  // Move focus to each new question so keyboard users start at the top of it.
  useEffect(() => {
    if (index > 0) questionRef.current?.focus();
  }, [index]);

  if (err) return <><h1>Quiz</h1><div className="notice bad" role="alert">{err} <a href={href({ screen: "song", id })}>Back to the song</a></div></>;
  if (!quiz) return <><h1>Quiz</h1><p aria-live="polite">Loading…</p></>;
  if (result) return <Results result={result} songId={id} onRetake={() => { setResult(null); setAnswers({}); setIndex(0); }} />;

  const q = quiz.questions[index]!;
  const total = quiz.questions.length;
  const chosen = answers[q.id];
  const isLast = index === total - 1;

  async function submit() {
    setBusy(true);
    try {
      setResult(await api.submitQuiz(id, answers));
      window.dispatchEvent(new Event(PROGRESS_CHANGED));
      window.scrollTo(0, 0);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <h1>Quiz</h1>
      <form className="card" onSubmit={(e) => { e.preventDefault(); if (isLast) void submit(); else setIndex(index + 1); }}>
        <div className="row spread">
          <span className="progress-text">Question {index + 1} of {total}</span>
          <span className="badge">{KIND_LABEL[q.kind]}</span>
        </div>
        <fieldset style={{ marginTop: "1rem" }}>
          <legend>
            <h2 ref={questionRef} tabIndex={-1} style={{ fontSize: "1.25rem", margin: 0 }}>{q.prompt}</h2>
          </legend>
          <div className="options">
            {q.options.map((o, i) => (
              <label key={i} className="option">
                <input type="radio" name={q.id} checked={chosen === i} onChange={() => setAnswers({ ...answers, [q.id]: i })} />
                <span className="letter" aria-hidden="true">{LETTERS[i]}</span>
                {o}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="row spread">
          <button type="button" className="quiet" disabled={index === 0} onClick={() => setIndex(index - 1)}>← Back</button>
          <button type="submit" className="primary big" disabled={chosen === undefined || busy}>
            {isLast ? (busy ? "Checking…" : "Check my answers") : "Next →"}
          </button>
        </div>
      </form>
      <p><a href={href({ screen: "song", id })}>Back to the song</a></p>
    </>
  );
}

function Results({ result, songId, onRetake }: { result: QuizResult; songId: string; onRetake: () => void }) {
  const { blank_score: b, understanding_score: u } = result;
  const [summary, setSummary] = useState<SongSummary | null>(null);
  useEffect(() => {
    api.progress().then((p) => setSummary(p.songs.find((s) => s.id === songId) ?? null)).catch(() => setSummary(null));
  }, [songId, result]);
  return (
    <>
      <h1>Your results</h1>
      <div className="card">
        <div className="scores">
          <div className="score">
            <div className="muted">Remembering the song</div>
            <div className="big-num">{b.correct} / {b.total}</div>
          </div>
          <div className="score">
            <div className="muted">Understanding</div>
            <div className="big-num">{u.correct} / {u.total}</div>
          </div>
        </div>
        <p className="small muted" style={{ marginTop: "0.9rem", marginBottom: 0 }}>
          These are scored separately: knowing the words of a song is not the same as being able to use the idea.
        </p>
      </div>

      {result.missed_facts.length > 0 && (
        <section className="card" aria-labelledby="review-h">
          <h2 id="review-h">Facts to review</h2>
          <ul className="facts">
            {result.missed_facts.map((f) => (
              <li key={f.id} className="fact">
                <span className="fact-id" aria-hidden="true">{f.id}</span>
                <span>{f.statement}</span>
              </li>
            ))}
          </ul>
          {summary && (
            <ResingPanel songId={songId} currentGenre={summary.genre} factIds={result.missed_facts.map((f) => f.id)}
                         idPrefix="resing-results" />
          )}
        </section>
      )}

      {summary && (
        <div className="notice info" role="status">
          <strong>Next review</strong>
          {reviewText(summary.review)} <a href={href({ screen: "progress" })}>See all your progress</a>
        </div>
      )}

      <section className="card" aria-labelledby="answers-h">
        <h2 id="answers-h">Answers</h2>
        {result.results.map((r, n) => (
          <div key={r.id} className={`result ${r.correct ? "right" : "wrong"}`}>
            <div className="result-head">
              <span className="mark" aria-hidden="true">{r.correct ? "✓" : "✗"}</span>
              <span>Question {n + 1}: {r.correct ? "Correct" : "Not quite"}</span>
            </div>
            <p style={{ margin: "0 0 0.3rem" }}>{r.prompt}</p>
            {!r.correct && (
              <p className="answer-line">
                Your answer: {r.chosen_index === null ? "no answer" : r.options[r.chosen_index]}
              </p>
            )}
            <p className="answer-line"><strong>Answer: {r.options[r.answer_index]}</strong></p>
            <p className="answer-line muted">{r.explanation}</p>
          </div>
        ))}
      </section>

      <div className="row">
        <a className="button primary" href={href({ screen: "song", id: songId })}>Listen again</a>
        <button onClick={onRetake}>Try the quiz again</button>
        <a className="button" href="#/">Make a new song</a>
      </div>
    </>
  );
}
