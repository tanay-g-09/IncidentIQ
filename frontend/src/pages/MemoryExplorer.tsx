import { useState } from "react";
import { Link } from "react-router-dom";
import { api, type MemoryGroup } from "../api";
import { OutcomeBadge, useDocumentTitle } from "../ui";

export default function MemoryExplorer() {
  useDocumentTitle("Memory explorer");
  const [q, setQ] = useState("");
  const [res, setRes] = useState<{ state: string; message: string; results: MemoryGroup[] } | null>(null);
  const [ref, setRef] = useState<{ state: string; text: string | null; message?: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const search = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setErr(null); setRef(null);
    try { setRes(await api.memorySearch(q)); } catch (ex) { setErr((ex as Error).message); } finally { setBusy(false); }
  };
  const reflect = async () => {
    setBusy(true);
    try { setRef(await api.reflect(q)); } catch (ex) { setErr((ex as Error).message); } finally { setBusy(false); }
  };

  return (
    <>
      <h1>Memory explorer</h1>
      <p className="sub">Live results from Hindsight. Outcome status comes from IncidentIQ&apos;s own records, not from the memory text.</p>
      <form className="card row" onSubmit={search}>
        <input aria-label="Memory query" style={{ flex: 1 }} minLength={2} required value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. orders-api database connection timeouts" />
        <button className="primary" disabled={busy}>Recall</button>
        <button type="button" onClick={reflect} disabled={busy || q.length < 3}>Reflect</button>
      </form>
      <p className="sr-only" role="status" aria-live="polite">{busy ? "Searching memory" : res ? `${res.results.length} memories found` : ""}</p>
      {err && <div className="banner bad" role="alert">{err}</div>}
      {res && res.state !== "ok" && <div className="banner bad">Memory {res.state}. {res.message}</div>}
      {res?.state === "ok" && res.results.length === 0 && <div className="card empty">No memories matched. Memory only contains outcomes that have been recorded and retained.</div>}
      {res?.results.map((g, i) => (
        <div className="card" key={i}>
          <div className="row">{g.source_incident_ref ? <span className="ref">{g.source_incident_ref}</span> : <span className="badge">no source id</span>}
            <OutcomeBadge v={g.outcome_status} />{g.score !== null && <span className="muted">score {g.score.toFixed?.(2) ?? g.score}</span>}
            {g.outcome_status === "UNKNOWN" && <span className="muted">(not traceable to a record in this database)</span>}</div>
          <ul className="tight">{g.texts.map((t, j) => <li key={j}>{t}</li>)}</ul>
        </div>
      ))}
      {ref && <div className={`banner ${ref.state === "ok" ? "info" : "bad"}`}>{ref.state === "ok" ? <><b>Reflection:</b> {ref.text}</> : `Reflect ${ref.state}. ${ref.message ?? ""}`}</div>}
      <p className="muted">New outcomes are added from an incident page. <Link to="/incidents">Browse incidents</Link></p>
    </>
  );
}
