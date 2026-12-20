import { Link } from "react-router-dom";
import { api } from "../api";
import { Async, useDocumentTitle, fmt, useAsync } from "../ui";

const Dist = ({ title, data }: { title: string; data: Record<string, number> }) => {
  const total = Object.values(data).reduce((a, b) => a + b, 0) || 1;
  return (
    <div className="card"><b>{title}</b>
      {Object.keys(data).length === 0 && <div className="muted">No data</div>}
      {Object.entries(data).map(([k, v]) => (
        <div key={k} className="row" style={{ marginTop: 4 }}>
          <span style={{ width: 130 }}>{k}</span>
          <div aria-hidden="true" style={{ flex: 1, background: "var(--surface-2)", borderRadius: 4, height: 10 }}><div style={{ width: `${(v / total) * 100}%`, background: "var(--accent)", height: 10, borderRadius: 4 }} /></div>
          <span style={{ width: 28, textAlign: "right" }}>{v}</span>
        </div>
      ))}
    </div>
  );
};

export default function Insights() {
  useDocumentTitle("Patterns and analytics");
  const ov = useAsync(api.overview);
  const pt = useAsync(api.patterns);
  const o = ov.data;
  return (
    <>
      <h1>Patterns &amp; analytics</h1>
      <p className="sub">All numbers are computed from stored records. Sample sizes are shown; small samples are labelled tentative.</p>
      <h2>Recurring patterns</h2>
      <Async {...pt} retry={pt.reload}>
        {pt.data && <p className="muted">{pt.data.note} Sample: {pt.data.sample_size} incidents.</p>}
        {pt.data?.patterns.length === 0 && <div className="card empty">No recurring groups yet. Patterns appear once two or more incidents share a service and category.</div>}
        {pt.data?.patterns.map((p, i) => (
          <div className="card" key={i}>
            <div className="row"><b>{p.service}</b><span className="badge">{p.category}</span><span className="badge">{p.count} incidents</span>
              <span className={`badge ${p.confidence === "established" ? "ok" : "warn"}`}>{p.confidence}</span></div>
            <div className="muted">{fmt(p.date_range[0])} → {fmt(p.date_range[1])}</div>
            <div>{p.incident_refs.map((r) => <span key={r} className="ref" style={{ marginRight: 4 }}>{r}</span>)}</div>
            {p.verified_root_causes.length > 0 && <div>Verified causes: {p.verified_root_causes.join("; ")}</div>}
          </div>
        ))}
      </Async>
      <h2>Operations</h2>
      <Async {...ov} retry={ov.reload}>
        {o && (
          <>
            <p className="muted">Sample: {o.sample.incidents} incidents{o.sample.date_range ? `, ${fmt(o.sample.date_range[0])} → ${fmt(o.sample.date_range[1])}` : ""}.</p>
            <div className="cols"><Dist title="By severity" data={o.incidents.by_severity} /><Dist title="By status" data={o.incidents.by_status} /><Dist title="By category" data={o.incidents.by_category} /><Dist title="Outcome labels" data={Object.fromEntries(Object.entries(o.outcomes).filter(([k]) => ["VERIFIED", "UNVERIFIED", "PARTIAL", "FAILED"].includes(k)))} /></div>
            <div className="cols">
              <Dist title="Recommendation decisions" data={Object.fromEntries(Object.entries(o.recommendations).filter(([k]) => k !== "total"))} />
              <div className="card"><b>Investigations</b>
                <div>Total {o.investigations.total} · completed {o.investigations.completed} · failed {o.investigations.failed}</div>
                <div>Avg tokens: {o.investigations.avg_tokens ?? "n/a"} · avg latency: {o.investigations.avg_latency_ms ?? "n/a"} ms · avg LLM calls: {o.investigations.avg_llm_calls ?? "n/a"}</div>
                <div className="muted">Memory use: {Object.entries(o.investigations.memory_status).map(([k, v]) => `${k} ${v}`).join(", ") || "none yet"}</div></div>
            </div>
          </>
        )}
      </Async>
      <p className="muted"><Link to="/incidents">View incidents</Link></p>
    </>
  );
}
