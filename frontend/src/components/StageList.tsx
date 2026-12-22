import type { Status } from "../types";

const STAGES: { status: Status; label: string }[] = [
  { status: "writing_facts", label: "Facts" },
  { status: "writing_lyrics", label: "Lyrics" },
  { status: "ready_for_review", label: "Your check" },
  { status: "writing_quiz", label: "Quiz" },
  { status: "composing", label: "Music" },
  { status: "ready", label: "Ready" },
];

export const STAGE_MESSAGE: Record<Status, string> = {
  writing_facts: "Writing the facts…",
  writing_lyrics: "Writing the lyrics from the facts…",
  ready_for_review: "Check the facts and lyrics, then make your song.",
  writing_quiz: "Writing your quiz…",
  composing: "Making the music. This usually takes a minute or two.",
  ready: "Your song is ready.",
  failed: "Something went wrong.",
};

/** Shows where the song is. Stages only; never an invented percentage. */
export default function StageList({ status, failedStage }: { status: Status; failedStage: Status | null }) {
  const at = STAGES.findIndex((s) => s.status === (status === "failed" ? failedStage : status));
  return (
    <ol className="stages" aria-label="Progress">
      {STAGES.map((s, i) => {
        const state = i < at || status === "ready" ? "done" : i === at ? (status === "failed" ? "failed" : "current") : "todo";
        const spoken = { done: "done", current: "in progress", failed: "stopped here", todo: "not started" }[state];
        return (
          <li key={s.status} className={`stage ${state === "failed" ? "current" : state}`} aria-current={state === "current" ? "step" : undefined}>
            <span className="dot" aria-hidden="true">{state === "done" ? "✓" : state === "failed" ? "!" : ""}</span>
            {s.label}
            <span className="visually-hidden">: {spoken}</span>
          </li>
        );
      })}
    </ol>
  );
}
