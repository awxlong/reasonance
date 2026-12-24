import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";
import { BUSY, type Health, type Song } from "./types";

const POLL_MS = 1500;

/** Loads a song and keeps polling while a stage is running. */
export function useSong(id: string) {
  const [song, setSong] = useState<Song | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<number | undefined>(undefined);

  const load = useCallback(async () => {
    window.clearTimeout(timer.current);
    try {
      const s = await api.getSong(id);
      setSong(s);
      setError(null);
      if (BUSY.includes(s.status)) timer.current = window.setTimeout(load, POLL_MS);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
      if (!(e instanceof ApiError && e.status === 404)) timer.current = window.setTimeout(load, POLL_MS * 3);
    }
  }, [id]);

  useEffect(() => {
    setSong(null);
    void load();
    return () => window.clearTimeout(timer.current);
  }, [load]);

  /** Use after an action that changes the song: shows the result and resumes polling. */
  const update = useCallback(
    (s: Song) => {
      setSong(s);
      if (BUSY.includes(s.status)) {
        window.clearTimeout(timer.current);
        timer.current = window.setTimeout(load, POLL_MS);
      }
    },
    [load],
  );

  return { song, error, reload: load, update };
}

export function useHealth(intervalMs = 30000) {
  const [health, setHealth] = useState<Health | null>(null);
  const [unreachable, setUnreachable] = useState(false);
  const check = useCallback(async () => {
    try {
      setHealth(await api.health());
      setUnreachable(false);
    } catch {
      setUnreachable(true);
    }
  }, []);
  useEffect(() => {
    void check();
    const t = window.setInterval(check, intervalMs);
    return () => window.clearInterval(t);
  }, [check, intervalMs]);
  return { health, unreachable, check };
}

export function useTheme() {
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    const saved = localStorage.getItem("reasonance-theme") ?? localStorage.getItem("mindbeat-theme");
    if (saved === "light" || saved === "dark") return saved;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  });
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("reasonance-theme", theme);
  }, [theme]);
  return { theme, toggle: () => setTheme((t) => (t === "light" ? "dark" : "light")) };
}
