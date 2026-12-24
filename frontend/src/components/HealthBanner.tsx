import type { Health } from "../types";

interface Props {
  health: Health | null;
  unreachable: boolean;
  check: () => void;
}

/** Says which local service is down and how to start it. */
export default function HealthBanner({ health, unreachable, check }: Props) {
  if (unreachable) {
    return (
      <div className="notice bad" role="alert">
        <strong>The Reasonance server is not running.</strong>
        Start it from the repository folder:
        <code className="cmd">cd backend && uv run uvicorn app.main:app --reload --port 8000</code>
        <button className="quiet" onClick={check}>Check again</button>
      </div>
    );
  }
  const down = health ? [health.llm, health.music].filter((s) => !s.ok) : [];
  if (down.length === 0) return null;
  return (
    <div className="notice warn" role="status">
      {down.map((s) => (
        <div key={s.name} style={{ marginBottom: "0.6rem" }}>
          <strong>{s.name} is not available: {s.detail}</strong>
          {s.start_hint && (
            <>
              Start it with:
              <code className="cmd">{s.start_hint}</code>
            </>
          )}
        </div>
      ))}
      <button className="quiet" onClick={check}>Check again</button>
    </div>
  );
}
