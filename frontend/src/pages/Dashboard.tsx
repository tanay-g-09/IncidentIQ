import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import { Async, SeverityBadge, StatusBadge, fmt, useAsync } from "../ui";

export default function Dashboard() {
  const ov = useAsync(api.overview);
  const recent = useAsync(() => api.incidents("page_size=6"));
  const status = useAsync(api.status);
  const nav = useNavigate();
  const o = ov.data;
  return (
    <>
      <h1>Dashboard</h1>
      <p className="sub">Computed from your recorded incidents. Nothing here is sample data.</p>
      {status.data && status.data.memory.state !== "up" && (
        <div className="banner warn">Memory (Hindsight) is {status.data.memory.state}: investigations will run <b>without</b> historical recall. {status.data.memory.message}</div>
      )}
      {status.data && !status.data.llm.configured && (
        <div className="banner warn">No LLM provider key configured. You can create incidents and see the evidence pack, but AI investigation is unavailable.</div>
      )}
      <Async {...ov} retry={ov.reload}>
        {o && (
          <div className="grid">
            <div className="card tile"><div className="n">{o.incidents.total}</div><div className="l">Incidents</div></div>
            <div className="card tile"><div className="n">{o.incidents.open}</div><div className="l">Open</div></div>
            <div className="card tile"><div className="n">{o.incidents.critical_open}</div><div className="l">Critical &amp; open</div></div>
            <div className="card tile"><div className="n">{o.outcomes.VERIFIED ?? 0}</div><div className="l">Verified outcomes in memory</div></div>
            <div className="card tile"><div className="n">{o.resolution.mean_hours_to_resolve ?? "—"}</div><div className="l">Mean hours to resolve (n={o.resolution.resolved_count})</div></div>
          </div>
        )}
      </Async>
      <h2>Recent incidents</h2>
      <Async {...recent} retry={recent.reload}>
        {recent.data && recent.data.items.length === 0 ? (
          <div className="card empty">No incidents yet. <Link to="/new">Create the first one</Link>.</div>
        ) : (
          <div className="card" style={{ padding: 0 }}>
            <table>
              <thead><tr><th>ID</th><th>Title</th><th>Service</th><th>Severity</th><th>Status</th><th>Created</th></tr></thead>
              <tbody>
                {recent.data?.items.map((i) => (
                  <tr key={i.id} className="click" onClick={() => nav(`/incidents/${i.id}`)}>
                    <td><span className="ref">{i.ref}</span></td>
                    <td><Link to={`/incidents/${i.id}`}>{i.title}</Link>{i.simulated && <span className="badge" style={{ marginLeft: 6 }}>simulated</span>}</td>
                    <td>{i.service}</td><td><SeverityBadge v={i.severity} /></td><td><StatusBadge v={i.status} /></td><td>{fmt(i.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Async>
    </>
  );
}
