import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { Async, SeverityBadge, StatusBadge, fmt, useAsync } from "../ui";

const STATUSES = ["NEW", "TRIAGED", "INVESTIGATING", "AWAITING_APPROVAL", "RESOLVING", "VERIFYING", "RESOLVED", "ESCALATED", "FAILED", "REOPENED"];

export default function Incidents() {
  const [sp] = useSearchParams();
  const [q, setQ] = useState(sp.get("q") ?? "");
  const [status, setStatus] = useState(sp.get("status") ?? "");
  const [severity, setSeverity] = useState(sp.get("severity") ?? "");
  const [environment, setEnvironment] = useState(sp.get("environment") ?? "");
  const [page, setPage] = useState(1);
  const nav = useNavigate();
  const params = new URLSearchParams({ page: String(page), page_size: "15" });
  if (q) params.set("q", q);
  if (status) params.set("status", status);
  if (severity) params.set("severity", severity);
  if (environment) params.set("environment", environment);
  const list = useAsync(() => api.incidents(params.toString()), [params.toString()]);
  const reset = (fn: (v: string) => void) => (e: { target: { value: string } }) => { fn(e.target.value); setPage(1); };
  const d = list.data;
  const pages = d ? Math.max(1, Math.ceil(d.total / d.page_size)) : 1;
  return (
    <>
      <div className="row spread"><h1 style={{ margin: 0 }}>Incidents</h1><Link to="/new"><button className="primary">New incident</button></Link></div>
      <div className="card cols" style={{ gridTemplateColumns: "2fr 1fr 1fr 1fr" }}>
        <div><label htmlFor="q">Search</label><input id="q" value={q} onChange={reset(setQ)} placeholder="title, description, service, ID" /></div>
        <div><label htmlFor="st">Status</label><select id="st" value={status} onChange={reset(setStatus)}><option value="">All</option>{STATUSES.map((s) => <option key={s}>{s}</option>)}</select></div>
        <div><label htmlFor="sv">Severity</label><select id="sv" value={severity} onChange={reset(setSeverity)}><option value="">All</option>{["critical", "high", "medium", "low"].map((s) => <option key={s}>{s}</option>)}</select></div>
        <div><label htmlFor="en">Environment</label><select id="en" value={environment} onChange={reset(setEnvironment)}><option value="">All</option>{["production", "staging", "dev", "test"].map((s) => <option key={s}>{s}</option>)}</select></div>
      </div>
      <Async {...list} retry={list.reload}>
        {d && d.items.length === 0 ? (
          <div className="card empty">No incidents match these filters.</div>
        ) : (
          <div className="card" style={{ padding: 0 }}>
            <table>
              <thead><tr><th>ID</th><th>Title</th><th>Service</th><th>Env</th><th>Severity</th><th>Status</th><th>Created</th></tr></thead>
              <tbody>
                {d?.items.map((i) => (
                  <tr key={i.id} className="click" onClick={() => nav(`/incidents/${i.id}`)}>
                    <td><span className="ref">{i.ref}</span></td><td><Link to={`/incidents/${i.id}`}>{i.title}</Link></td>
                    <td>{i.service}</td><td>{i.environment}</td><td><SeverityBadge v={i.severity} /></td><td><StatusBadge v={i.status} /></td><td>{fmt(i.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {d && d.total > 0 && (
          <div className="row spread muted">
            <span>{d.total} incident{d.total === 1 ? "" : "s"} · page {d.page} of {pages}</span>
            <span className="row"><button disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button><button disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button></span>
          </div>
        )}
      </Async>
    </>
  );
}
