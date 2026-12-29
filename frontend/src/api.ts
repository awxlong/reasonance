import type { Fact, Genre, Health, Level, Lyrics, Progress, QuizPublic, QuizResult, Song } from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

/** FastAPI errors are either {detail: "text"} or {detail: [{loc, msg}, ...]} (validation). */
export function errorMessage(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d: { loc?: unknown[]; msg?: string }) => {
        const where = (d.loc ?? []).filter((p) => p !== "body").join(" › ");
        const msg = (d.msg ?? "is not valid").replace(/^Value error, /, "");
        return where ? `${where}: ${msg}` : msg;
      })
      .join("; ");
  }
  if (status === 0) return "Cannot reach the Reasonance server. Is the backend running?";
  return `Something went wrong (HTTP ${status}).`;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(errorMessage(null, 0), 0);
  }
  const data: unknown = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(errorMessage(data, res.status), res.status);
  return data as T;
}

export const api = {
  health: () => request<Health>("GET", "/api/health"),
  listSongs: () => request<Song[]>("GET", "/api/songs"),
  createSong: (concept: string, genre: Genre, level: Level) =>
    request<{ song_id: string }>("POST", "/api/songs", { concept, genre, level }),
  getSong: (id: string) => request<Song>("GET", `/api/songs/${id}`),
  saveSong: (id: string, patch: { facts?: Fact[]; main_fact_id?: string; lyrics?: Lyrics }) =>
    request<Song>("PATCH", `/api/songs/${id}`, patch),
  regenerate: (id: string, part: "facts" | "lyrics") =>
    request<Song>("POST", `/api/songs/${id}/regenerate?part=${part}`),
  retry: (id: string) => request<Song>("POST", `/api/songs/${id}/retry`),
  makeAudio: (id: string, again = false) =>
    request<Song>("POST", `/api/songs/${id}/audio${again ? "?again=true" : ""}`),
  getQuiz: (id: string) => request<QuizPublic>("GET", `/api/songs/${id}/quiz`),
  submitQuiz: (id: string, answers: Record<string, number>) =>
    request<QuizResult>("POST", `/api/songs/${id}/quiz/submit`, { answers }),
  progress: () => request<Progress>("GET", "/api/progress"),
  resing: (id: string, genre: Genre, factIds?: string[]) =>
    request<{ song_id: string }>("POST", `/api/songs/${id}/resing`, factIds ? { genre, fact_ids: factIds } : { genre }),
};
