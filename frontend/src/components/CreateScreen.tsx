import { useEffect, useState, type FormEvent, type KeyboardEvent } from "react";
import { api, ApiError } from "../api";
import { go, href } from "../route";
import { GENRES, LEVELS, type Genre, type Level, type Song } from "../types";

export const GENRE_LABEL: Record<Genre, { name: string; hint: string; icon: string }> = {
  pop: { name: "Pop", hint: "Bright and catchy", icon: "✦" },
  rap: { name: "Rap", hint: "Punchy rhymes", icon: "◆" },
  rock: { name: "Rock", hint: "Loud and bold", icon: "⚡" },
  lullaby: { name: "Lullaby", hint: "Soft and slow", icon: "☾" },
  jazz: { name: "Jazz", hint: "Smooth and swingy", icon: "♫" },
};

const LEVEL_LABEL: Record<Level, { name: string; hint: string }> = {
  beginner: { name: "Beginner", hint: "New to this topic" },
  intermediate: { name: "Intermediate", hint: "I know the basics" },
};

const EXAMPLES = ["how photosynthesis works", "the water cycle", "how vaccines work", "why the Moon has phases"];

export default function CreateScreen() {
  const [concept, setConcept] = useState("");
  const [genre, setGenre] = useState<Genre>("pop");
  const [level, setLevel] = useState<Level>("beginner");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [recent, setRecent] = useState<Song[]>([]);
  const [due, setDue] = useState(0);
  const [tab, setTab] = useState<"topic" | "notes">("topic");

  useEffect(() => {
    api.listSongs().then(setRecent).catch(() => setRecent([]));
    api.progress().then((p) => setDue(p.due.length)).catch(() => setDue(0));
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (concept.trim().length < 3) {
      setError("Type a science topic first, for example “how photosynthesis works”.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const { song_id } = await api.createSong(concept.trim(), genre, level);
      go({ screen: "song", id: song_id });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
      setBusy(false);
    }
  }

  return (
    <>
      <h1>Turn a science topic into a song</h1>
      {due > 0 && (
        <div className="notice info" role="status">
          <strong>{due === 1 ? "1 song is" : `${due} songs are`} due for review</strong>
          A quick listen and quiz now helps you remember. <a href={href({ screen: "progress" })}>Review now</a>
        </div>
      )}
      <p className="muted">Pick a topic, choose a style, and Reasonance writes the facts, a song to remember them, and a quiz.</p>

      <SourceTabs tab={tab} onChange={setTab} />
      {tab === "notes" && <NotesPanel />}
      <form className="card" onSubmit={submit} noValidate id="panel-topic" role="tabpanel" aria-labelledby="tab-topic"
            hidden={tab !== "topic"}>
        <div style={{ marginBottom: "1.25rem" }}>
          <label htmlFor="concept">What do you want to learn?</label>
          <input
            id="concept" type="text" value={concept} maxLength={120} autoComplete="off"
            placeholder="for example: how photosynthesis works"
            onChange={(e) => setConcept(e.target.value)}
            aria-describedby="concept-examples"
          />
          <div id="concept-examples" className="row small" style={{ marginTop: "0.5rem", gap: "0.4rem" }}>
            <span className="muted">Try:</span>
            {EXAMPLES.map((ex) => (
              <button key={ex} type="button" className="quiet small" style={{ minHeight: 40, padding: "0.2rem 0.6rem" }}
                onClick={() => setConcept(ex)}>
                {ex}
              </button>
            ))}
          </div>
        </div>

        <fieldset>
          <legend>Music style</legend>
          <div className="choices">
            {GENRES.map((g) => (
              <label key={g} className="choice">
                <input type="radio" name="genre" value={g} checked={genre === g} onChange={() => setGenre(g)} />
                <span aria-hidden="true">{GENRE_LABEL[g].icon}</span>
                <span>
                  {GENRE_LABEL[g].name}
                  <span className="hint">{GENRE_LABEL[g].hint}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset>
          <legend>Level</legend>
          <div className="choices">
            {LEVELS.map((l) => (
              <label key={l} className="choice">
                <input type="radio" name="level" value={l} checked={level === l} onChange={() => setLevel(l)} />
                <span>
                  {LEVEL_LABEL[l].name}
                  <span className="hint">{LEVEL_LABEL[l].hint}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>

        {error && <div className="notice bad" role="alert">{error}</div>}
        <button className="primary big" type="submit" disabled={busy}>
          {busy ? "Starting…" : "Write my song"}
        </button>
      </form>

      {recent.length > 0 && (
        <section className="card" aria-labelledby="recent-h">
          <h2 id="recent-h">Your songs</h2>
          <ul className="history">
            {recent.slice(0, 8).map((s) => (
              <li key={s.id}>
                <a href={href({ screen: "song", id: s.id })}>
                  <span>
                    <strong>{s.lyrics?.title ?? s.concept}</strong>
                    <span className="muted small"> · {s.concept}</span>
                  </span>
                  <span className="muted small">{GENRE_LABEL[s.genre].name}, {s.level}</span>
                </a>
              </li>
            ))}
          </ul>
          <p style={{ margin: "0.8rem 0 0" }}><a href={href({ screen: "progress" })}>See all your songs, scores and reviews</a></p>
        </section>
      )}
    </>
  );
}

const TABS = [
  { id: "topic", label: "Type a topic" },
  { id: "notes", label: "From my notes" },
] as const;

/** Where the facts come from. Arrow keys move between tabs, as in the WAI-ARIA tabs pattern. */
function SourceTabs({ tab, onChange }: { tab: "topic" | "notes"; onChange: (t: "topic" | "notes") => void }) {
  function onKey(e: KeyboardEvent<HTMLButtonElement>) {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const next = tab === "topic" ? "notes" : "topic";
    onChange(next);
    document.getElementById(`tab-${next}`)?.focus();
  }
  return (
    <div className="tabs" role="tablist" aria-label="Where the facts come from">
      {TABS.map((t) => (
        <button key={t.id} id={`tab-${t.id}`} type="button" role="tab" className="tab"
                aria-selected={tab === t.id} aria-controls={`panel-${t.id}`} tabIndex={tab === t.id ? 0 : -1}
                onClick={() => onChange(t.id)} onKeyDown={onKey}>
          {t.label}
          {t.id === "notes" && <span className="badge">Coming soon</span>}
        </button>
      ))}
    </div>
  );
}

function NotesPanel() {
  return (
    <section className="card" id="panel-notes" role="tabpanel" aria-labelledby="tab-notes">
      <h2>Make a song from your own notes</h2>
      <p>
        Soon you will be able to take a photo of your class notes and get a song about exactly what your
        course says, in the language you study in.
      </p>
      <ol className="steps-list">
        <li>Take a photo or screenshot of your notes.</li>
        <li>Reasonance reads the writing, and you fix anything it read wrongly.</li>
        <li>It picks out the key facts, showing where each one came from in your notes.</li>
        <li>Choose a language and a style, and it sings them, then quizzes you.</li>
      </ol>
      <p className="small muted" style={{ margin: 0 }}>
        Like everything in Reasonance, this will run on your own computer: your notes never leave it. For now,
        type your topic in the other tab.
      </p>
    </section>
  );
}
