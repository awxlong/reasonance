import type { Fact } from "../types";

interface Props {
  facts: Fact[];
  mainFactId: string | null;
  editable: boolean;
  onChange?: (facts: Fact[], mainFactId: string) => void;
}

export function AiNotice() {
  return (
    <p className="notice info small" style={{ marginBottom: "1rem" }}>
      <strong>Written by AI.</strong> AI can make mistakes. Check these facts against your course material or textbook.
    </p>
  );
}

export default function FactsEditor({ facts, mainFactId, editable, onChange }: Props) {
  const main = mainFactId ?? facts[0]?.id ?? "";
  const set = (i: number, patch: Partial<Fact>) =>
    onChange?.(facts.map((f, j) => (j === i ? { ...f, ...patch } : f)), main);

  if (!editable) {
    return (
      <ul className="facts">
        {facts.map((f) => (
          <li key={f.id} className={`fact ${f.id === main ? "main" : ""}`}>
            <span className="fact-id" aria-hidden="true">{f.id}</span>
            <span>
              {highlight(f.statement, f.key_term)}
              {f.id === main && <> <span className="badge">Main fact · in the chorus</span></>}
            </span>
          </li>
        ))}
      </ul>
    );
  }

  return (
    <ul className="facts">
      {facts.map((f, i) => (
        <li key={f.id} className={`fact ${f.id === main ? "main" : ""}`}>
          <span className="fact-id" aria-hidden="true">{f.id}</span>
          <div style={{ display: "grid", gap: "0.4rem" }}>
            <label className="visually-hidden" htmlFor={`fact-${f.id}`}>Fact {f.id}</label>
            <textarea id={`fact-${f.id}`} rows={2} value={f.statement} onChange={(e) => set(i, { statement: e.target.value })} />
            <div className="row small" style={{ gap: "0.5rem" }}>
              <label htmlFor={`term-${f.id}`} style={{ margin: 0 }}>Key term</label>
              <input id={`term-${f.id}`} type="text" value={f.key_term} style={{ maxWidth: 240, minHeight: 44 }}
                onChange={(e) => set(i, { key_term: e.target.value })} />
              <label className="row" style={{ margin: 0, gap: "0.35rem", fontWeight: 500, minHeight: 44 }}>
                <input type="radio" name="main-fact" checked={f.id === main} onChange={() => onChange?.(facts, f.id)}
                  style={{ width: "1.1rem", height: "1.1rem", accentColor: "var(--accent)" }} />
                Main fact
              </label>
            </div>
          </div>
        </li>
      ))}
    </ul>
  );
}

function highlight(statement: string, term: string) {
  const i = statement.toLowerCase().indexOf(term.toLowerCase());
  if (!term || i < 0) return statement;
  return (
    <>
      {statement.slice(0, i)}
      <span className="key-term">{statement.slice(i, i + term.length)}</span>
      {statement.slice(i + term.length)}
    </>
  );
}
