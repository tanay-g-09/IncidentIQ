import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useSurface } from "../shell";
import { Async, CountTile, SeverityBadge, StatusBadge, TableScroll, fmt, useAsync, useDocumentTitle } from "../ui";

export default function Dashboard() {
  useDocumentTitle("Home");
  const surfaceRef = useSurface();
  const ov = useAsync(api.overview);
  const recent = useAsync(() => api.incidents("page_size=6"));
  const status = useAsync(api.status);
  const nav = useNavigate();
  const o = ov.data;
  return (
    <>
      <section className="hero">
        <p className="eyebrow">Incident investigation with memory</p>
        <h1 className="hero-title">Find the cause, not just the symptom.</h1>
        <p className="hero-sub">Evidence-cited analysis, history that remembers what actually worked, and a human on every decision.</p>
        <div className="row">
          <Link to="/new" className="btn primary">Report an incident</Link>
          <Link to="/incidents" className="btn">Browse incidents</Link>
        </div>
      </section>

      <div className="surface-panel" ref={surfaceRef}>
        {status.data && status.data.memory.state !== "up" && (
          <div className="banner warn" role="status">Memory (Hindsight) is {status.data.memory.state}: investigations will run <b>without</b> historical recall. {status.data.memory.message}</div>
        )}
        {status.data && !status.data.llm.configured && (
          <div className="banner warn" role="status">No LLM provider key configured. You can create incidents and see the evidence pack, but AI investigation is unavailable.</div>
        )}
        <Async {...ov} retry={ov.reload}>
          {o && (
            <div className="grid">
              <CountTile value={o.incidents.total} label="Incidents" to="/incidents" />
              <CountTile value={o.incidents.open} label="Open" to="/incidents" />
              <CountTile value={o.incidents.critical_open} label="Critical & open" to="/incidents?severity=critical" />
              <CountTile value={o.outcomes.VERIFIED ?? 0} label="Verified outcomes in memory" to="/memory" />
              <CountTile value={o.resolution.mean_hours_to_resolve} label={`Mean hours to resolve (n=${o.resolution.resolved_count})`} to="/insights" />
            </div>
          )}
        </Async>
        <h2>Recent incidents</h2>
        <Async {...recent} retry={recent.reload}>
          {recent.data && recent.data.items.length === 0 ? (
            <div className="card empty">No incidents yet. <Link to="/new">Create the first one</Link>.</div>
          ) : (
            <div className="card" style={{ padding: 0 }}>
              <TableScroll label="Recent incidents"><table>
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
              </table></TableScroll>
            </div>
          )}
        </Async>
      </div>
    </>
  );
}
