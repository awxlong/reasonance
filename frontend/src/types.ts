// Mirrors backend/app/schemas.py, which is the source of truth for these shapes.

export const GENRES = ["pop", "rap", "rock", "lullaby", "jazz"] as const;
export type Genre = (typeof GENRES)[number];
export const LEVELS = ["beginner", "intermediate"] as const;
export type Level = (typeof LEVELS)[number];

export type Status =
  | "writing_facts"
  | "writing_lyrics"
  | "ready_for_review"
  | "writing_quiz"
  | "composing"
  | "ready"
  | "failed";

export interface Fact {
  id: string;
  statement: string;
  key_term: string;
}

export interface LyricLine {
  sung: string;
  display: string;
  fact_ids: string[];
}

export interface LyricSection {
  tag: string;
  lines: LyricLine[];
}

export interface Lyrics {
  title: string;
  sections: LyricSection[];
}

export interface Score {
  correct: number;
  total: number;
}

export type QuestionKind = "blank" | "understanding";

export interface QuestionPublic {
  id: string;
  kind: QuestionKind;
  fact_id: string;
  prompt: string;
  options: string[];
}

export interface QuizPublic {
  song_id: string;
  questions: QuestionPublic[];
}

export interface QuestionResult extends QuestionPublic {
  chosen_index: number | null;
  answer_index: number;
  correct: boolean;
  explanation: string;
}

export interface QuizResult {
  song_id: string;
  blank_score: Score;
  understanding_score: Score;
  results: QuestionResult[];
  missed_facts: Fact[];
  submitted_at: string;
}

export interface Song {
  id: string;
  concept: string;
  genre: Genre;
  level: Level;
  status: Status;
  created_at: string;
  updated_at: string;
  facts: Fact[];
  main_fact_id: string | null;
  lyrics: Lyrics | null;
  warnings: string[];
  error: string | null;
  failed_stage: Status | null;
  rejected: "not_real" | "too_broad" | "not_science" | null;
  quiz_results: QuizResult[];
  audio_file: string | null;
  audio_note: string | null;
  audio_url: string | null;
  has_quiz: boolean;
  parent_id: string | null;
  focus_fact_ids: string[];
}

export interface ReviewStep {
  days: number;
  due_at: string;
  done_at: string | null;
}

export interface ReviewPlan {
  state: "not_started" | "upcoming" | "due" | "complete";
  steps: ReviewStep[];
  next_due_at: string | null;
}

export interface SongSummary {
  id: string;
  title: string;
  concept: string;
  genre: Genre;
  level: Level;
  status: Status;
  created_at: string;
  parent_id: string | null;
  attempts: number;
  latest_blank: Score | null;
  latest_understanding: Score | null;
  last_quiz_at: string | null;
  review: ReviewPlan;
}

export interface MissedFact {
  song_id: string;
  song_title: string;
  concept: string;
  genre: Genre;
  fact: Fact;
  times_missed: number;
  last_missed_at: string;
}

export interface Progress {
  songs: SongSummary[];
  due: SongSummary[];
  missed: MissedFact[];
}

export interface ServiceHealth {
  ok: boolean;
  name: string;
  detail: string;
  start_hint: string;
}

export interface Health {
  app: ServiceHealth;
  llm: ServiceHealth;
  music: ServiceHealth;
}

export const BUSY: Status[] = ["writing_facts", "writing_lyrics", "writing_quiz", "composing"];
