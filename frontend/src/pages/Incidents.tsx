import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { Async, SeverityBadge, StatusBadge, TableScroll, fmt, useAsync, useDebounced, useDocumentTitle } from "../ui";

const STATUSES = ["NEW", "TRIAGED", "INVESTIGATING", "AWAITING_APPROVAL", "RESOLVING", "VERIFYING", "RESOLVED", "ESCALATED", "FAILED", "REOPENED"];

export default function Incidents() {
  useDocumentTitle("Incidents");
  const [sp] = useSearchParams();
  const [q, setQ] = useState(sp.get("q") ?? "");
  const [status, setStatus] = useState(sp.get("status") ?? "");
  const [severity, setSeverity] = useState(sp.get("severity") ?? "");
  const [environment, setEnvironment] = useState(sp.get("environment") ?? "");
  const [page, setPage] = useState(1);
  const nav = useNavigate();
  const dq = useDebounced(q.trim(), 300); // one request per pause in typing, not per keystroke
  const params = new URLSearchParams({ page: String(page), page_size: "15" });
  if (dq) params.set("q", dq);
  if (status) params.set("status", status);
  if (severity) params.set("severity", severity);
  if (environment) params.set("environment", environment);
  const list = useAsync(() => api.incidents(params.toString()), [params.toString()]);
  const reset = (fn: (v: string) => void) => (e: { target: { value: string } }) => { fn(e.target.value); setPage(1); };
  const d = list.data;
  const pages = d ? Math.max(1, Math.ceil(d.total / d.page_size)) : 1;
  const filtered = Boolean(dq || status || severity || environment);
  return (
    <>
      <div className="row spread"><h1 style={{ margin: 0 }}>Incidents</h1><Link to="/new" className="btn primary">New incident</Link></div>
      <form className="card filters" role="search" aria-label="Filter incidents" onSubmit={(e) => e.preventDefault()}>
        <div><label htmlFor="q">Search</label><input id="q" type="search" value={q} onChange={reset(setQ)} placeholder="title, description, service, ID" /></div>
        <div><label htmlFor="st">Status</label><select id="st" value={status} onChange={reset(setStatus)}><option value="">All</option>{STATUSES.map((s) => <option key={s}>{s}</option>)}</select></div>
        <div><label htmlFor="sv">Severity</label><select id="sv" value={severity} onChange={reset(setSeverity)}><option value="">All</option>{["critical", "high", "medium", "low"].map((s) => <option key={s}>{s}</option>)}</select></div>
        <div><label htmlFor="en">Environment</label><select id="en" value={environment} onChange={reset(setEnvironment)}><option value="">All</option>{["production", "staging", "dev", "test"].map((s) => <option key={s}>{s}</option>)}</select></div>
      </form>
      <p className="sr-only" role="status" aria-live="polite">{d ? `${d.total} incident${d.total === 1 ? "" : "s"} found` : "Loading incidents"}</p>
      <Async {...list} retry={list.reload}>
        {d && d.items.length === 0 ? (
          <div className="card empty">{filtered ? "No incidents match these filters." : <>No incidents yet. <Link to="/new">Create the first one</Link>.</>}
            {filtered && <div><button onClick={() => { setQ(""); setStatus(""); setSeverity(""); setEnvironment(""); setPage(1); }}>Clear filters</button></div>}</div>
        ) : (
          <div className="card" style={{ padding: 0, opacity: list.loading ? 0.6 : 1, transition: "opacity .2s" }}>
            <TableScroll label="Incident list">
              <table>
                <caption className="sr-only">Incidents, newest first</caption>
                <thead><tr><th scope="col">ID</th><th scope="col">Title</th><th scope="col">Service</th><th scope="col">Env</th><th scope="col">Severity</th><th scope="col">Status</th><th scope="col">Created</th></tr></thead>
                <tbody>
                  {d?.items.map((i) => (
                    <tr key={i.id} className="click" onClick={() => nav(`/incidents/${i.id}`)}>
                      <td><span className="ref">{i.ref}</span></td><td><Link to={`/incidents/${i.id}`}>{i.title}</Link></td>
                      <td>{i.service}</td><td>{i.environment}</td><td><SeverityBadge v={i.severity} /></td><td><StatusBadge v={i.status} /></td><td>{fmt(i.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableScroll>
          </div>
        )}
        {d && d.total > 0 && (
          <nav className="row spread muted" aria-label="Pagination">
            <span>{d.total} incident{d.total === 1 ? "" : "s"} · page {d.page} of {pages}</span>
            <span className="row"><button disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button><button disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button></span>
          </nav>
        )}
      </Async>
    </>
  );
}
