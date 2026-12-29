import { useState } from "react";
import { api, ApiError } from "../api";
import { go } from "../route";
import { GENRES, type Genre } from "../types";
import { GENRE_LABEL } from "./CreateScreen";

/** Re-sing a song's weak facts as a new song in another style. */
export default function ResingPanel({ songId, currentGenre, factIds, idPrefix }: {
  songId: string;
  currentGenre: Genre;
  factIds?: string[];
  idPrefix: string;
}) {
  const others = GENRES.filter((g) => g !== currentGenre);
  const [genre, setGenre] = useState<Genre>(others[0]!);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const { song_id } = await api.resing(songId, genre, factIds);
      go({ screen: "song", id: song_id });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
      setBusy(false);
    }
  }

  return (
    <div className="resing">
      <fieldset>
        <legend id={`${idPrefix}-legend`}>Hear these facts again in a new style</legend>
        <div className="choices">
          {others.map((g) => (
            <label key={g} className="choice">
              <input type="radio" name={`${idPrefix}-genre`} value={g} checked={genre === g} onChange={() => setGenre(g)} />
              <span aria-hidden="true">{GENRE_LABEL[g].icon}</span>
              <span>{GENRE_LABEL[g].name}</span>
            </label>
          ))}
        </div>
      </fieldset>
      {error && <div className="notice bad" role="alert">{error}</div>}
      <button className="primary" onClick={start} disabled={busy}>
        {busy ? "Starting…" : `Make a ${GENRE_LABEL[genre].name.toLowerCase()} song from these facts`}
      </button>
      <p className="small muted" style={{ margin: "0.6rem 0 0" }}>
        The new song focuses on these facts, with a few others from the song if needed for the quiz. You can check
        the lyrics before it is sung.
      </p>
    </div>
  );
}
