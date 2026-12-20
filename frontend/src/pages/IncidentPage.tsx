import { useState } from "react";
import { useParams } from "react-router-dom";
import { api, type IncidentDetail, type Investigation, type Recommendation } from "../api";
import { Async, OutcomeBadge, Refs, RiskBadge, SeverityBadge, StatusBadge, TableScroll, fmt, useAsync, useDocumentTitle } from "../ui";

const NEEDS_REASON = ["REOPENED", "ESCALATED", "FAILED"];

export default function IncidentPage() {
  const { id = "" } = useParams();
  const q = useAsync(() => api.incident(id), [id]);
  const inc = q.data;
  useDocumentTitle(inc ? `${inc.ref} ${inc.title}` : "Incident");
  return (
    <Async {...q} retry={q.reload}>
      {inc && (
        <>
          <Header inc={inc} reload={q.reload} />
          <EvidenceSection inc={inc} reload={q.reload} />
          <InvestigationSection inc={inc} reload={q.reload} />
          <RecommendationsSection recs={inc.recommendations} reload={q.reload} />
          <OutcomeSection inc={inc} reload={q.reload} />
          <h2>Audit trail</h2>
          <div className="card">
            {inc.audit.map((a, i) => (
              <div key={i} className="row mono" style={{ gap: 12 }}>
                <span className="muted">{fmt(a.created_at)}</span><span>{a.actor}</span><b>{a.action}</b>
                <span className="muted">{a.meta && Object.keys(a.meta).length ? JSON.stringify(a.meta) : ""}</span>
              </div>
            ))}
          </div>
        </>
      )}
    </Async>
  );
}

function Header({ inc, reload }: { inc: IncidentDetail; reload: () => void }) {
  const [target, setTarget] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const go = async (t: string, r?: string) => {
    try { await api.transition(inc.id, t, r); setTarget(null); setReason(""); setErr(null); reload(); } catch (e) { setErr((e as Error).message); }
  };
  return (
    <>
      <div className="row"><span className="ref">{inc.ref}</span><StatusBadge v={inc.status} /><SeverityBadge v={inc.severity} />
        {inc.simulated && <span className="badge">simulated</span>}</div>
      <h1>{inc.title}</h1>
      <p className="sub">{inc.service} · {inc.environment} · {inc.category} · opened {fmt(inc.created_at)}</p>
      {inc.description && <div className="card">{inc.description}</div>}
      <div className="card">
        <div className="row"><b>Move to:</b>
          {inc.allowed_transitions.length === 0 && <span className="muted">No transitions available</span>}
          {inc.allowed_transitions.map((t) => (
            <button key={t} onClick={() => (NEEDS_REASON.includes(t) ? setTarget(t) : go(t))}>{t}</button>
          ))}
        </div>
        {target && (
          <div className="row" style={{ marginTop: 8 }}>
            <input aria-label={`Reason for ${target}`} placeholder={`Reason for ${target} (required)`} value={reason} onChange={(e) => setReason(e.target.value)} style={{ maxWidth: 420 }} />
            <button className="primary" onClick={() => go(target, reason)}>Confirm {target}</button><button onClick={() => setTarget(null)}>Cancel</button>
          </div>
        )}
        {err && <div className="banner bad" role="alert" style={{ marginTop: 8 }}>{err}</div>}
        <div className="muted" style={{ marginTop: 6, fontSize: 13 }}>Legal transitions come from the backend. Resolving requires a VERIFIED outcome.</div>
      </div>
    </>
  );
}

function EvidenceSection({ inc, reload }: { inc: IncidentDetail; reload: () => void }) {
  const [text, setText] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const add = async () => {
    try { await api.addEvidence(inc.id, { source: "pasted", content: text }); setText(""); setErr(null); reload(); } catch (e) { setErr((e as Error).message); }
  };
  return (
    <>
      <h2>Evidence</h2>
      {inc.evidence.length === 0 && <div className="card empty">No logs attached yet.</div>}
      {inc.evidence.map((e, n) => (
        <details className="card" key={e.id} open={n === 0}>
          <summary><b>E{n + 1}</b> · {e.source} · {e.line_count} lines · {e.groups.length} signature groups
            {e.redaction_count > 0 && <span className="badge warn" style={{ marginLeft: 8 }}>{e.redaction_count} secret(s) redacted</span>}</summary>
          {e.summary.injection_like_lines?.length > 0 && <div className="banner warn" style={{ marginTop: 8 }}>Instruction-like text at lines {e.summary.injection_like_lines.join(", ")}. It is treated as data and never followed.</div>}
          {e.summary.omitted_groups > 0 && <div className="banner info" style={{ marginTop: 8 }}>{e.summary.omitted_groups} low-priority groups ({e.summary.omitted_lines} lines) were left out of the model context.</div>}
          <TableScroll label={`Log groups for evidence E${n + 1}`}><table style={{ marginTop: 8 }}>
            <caption className="sr-only">De-duplicated log lines with original line numbers</caption>
            <thead><tr><th scope="col">Lines</th><th scope="col">Level</th><th scope="col">Count</th><th scope="col">Excerpt</th></tr></thead>
            <tbody>{e.groups.map((g, i) => (
              <tr key={i}><td className="mono">{g.first_line === g.last_line ? g.first_line : `${g.first_line}–${g.last_line}`}</td><td>{g.level}</td><td>×{g.count}</td><td className="mono">{g.excerpt}</td></tr>
            ))}</tbody>
          </table></TableScroll>
        </details>
      ))}
      <details className="card"><summary>Attach more logs</summary>
        <textarea value={text} onChange={(e) => setText(e.target.value)} aria-label="Additional log text" style={{ marginTop: 8 }} />
        {err && <div className="banner bad" role="alert">{err}</div>}
        <button disabled={!text.trim()} onClick={add}>Attach</button>
      </details>
    </>
  );
}

function InvestigationSection({ inc, reload }: { inc: IncidentDetail; reload: () => void }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const latest: Investigation | undefined = inc.investigations[inc.investigations.length - 1];
  const [reused, setReused] = useState(false);
  const run = async (force = false) => {
    setBusy(true); setErr(null); setReused(false);
    try { const r = await api.investigate(inc.id, force); setReused(Boolean(r.reused)); reload(); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <>
      <div className="row spread"><h2>Investigation</h2>
        <button className="primary" onClick={() => run(false)} disabled={busy} aria-busy={busy}>{busy ? "Investigating… (can take ~30s)" : latest ? "Re-run investigation" : "Start investigation"}</button></div>
      <div role="status" aria-live="polite">
        {busy && <span className="sr-only">Investigation running</span>}
        {reused && (
          <div className="banner info">Nothing has changed since the last investigation (same evidence, memory and prompt), so it was reused and no tokens were spent.
            {" "}<button onClick={() => run(true)} disabled={busy}>Run again anyway</button></div>
        )}
      </div>
      {err && <div className="banner bad" role="alert">{err}</div>}
      {!latest && <div className="card empty">Not investigated yet.</div>}
      {latest && <InvestigationView v={latest} />}
    </>
  );
}

function MemoryBanner({ v }: { v: Investigation }) {
  const map: Record<string, [string, string]> = {
    recalled: ["ok", `Memory used: ${v.memory_message}.`],
    no_relevant_memory: ["info", "Memory was queried but returned no historical cases. This analysis uses current evidence only."],
    unavailable: ["bad", `Memory unavailable — historical recall did NOT happen. ${v.memory_message}`],
    disabled: ["warn", "Memory is disabled — no historical recall was attempted."],
  };
  const [cls, msg] = map[v.memory_status] ?? ["info", v.memory_status];
  return <div className={`banner ${cls}`}>{msg}</div>;
}

function InvestigationView({ v }: { v: Investigation }) {
  const r = v.result;
  const idx = r.evidence_index as Record<string, { source: string }> | undefined;
  return (
    <>
      <MemoryBanner v={v} />
      {v.status === "failed" && <div className="banner bad" role="alert"><b>Investigation failed.</b> {v.error}</div>}
      {v.warnings.filter((w) => !w.startsWith("Memory unavailable")).map((w, i) => <div className="banner warn" key={i}>{w}</div>)}
      {v.status === "completed" && (
        <>
          <div className="card"><b>Summary</b><p style={{ margin: "4px 0" }}>{r.summary}</p>
            {r.affected_components && r.affected_components.length > 0 && <div className="muted">Affected: {r.affected_components.join(", ")}</div>}</div>
          <div className="cols">
            <div className="card"><b>Observed in current evidence</b>
              {r.observations?.length ? <ul className="tight">{r.observations.map((o, i) => <li key={i}>{o.statement} <Refs refs={o.evidence_refs} index={idx} /></li>)}</ul> : <p className="muted">None cited.</p>}
              <b>Missing information</b>
              {r.missing_information?.length ? <ul className="tight">{r.missing_information.map((m, i) => <li key={i}>{m}</li>)}</ul> : <p className="muted">None listed.</p>}</div>
            <div className="card"><b>Historical context</b>
              {r.historical_comparisons?.length ? r.historical_comparisons.map((c, i) => (
                <div key={i} style={{ marginTop: 8 }}>
                  <span className="ref">{c.incident_ref ?? c.memory_id}</span> <OutcomeBadge v={c.outcome_status} /> <span className={`badge ${c.relevant ? "info" : ""}`}>{c.relevant ? "relevant" : "not applicable"}</span>
                  <div>{c.why}</div>
                  {c.similarities.length > 0 && <div><span className="muted">Similar:</span> {c.similarities.join("; ")}</div>}
                  {c.differences.length > 0 && <div><span className="muted">Different:</span> {c.differences.join("; ")}</div>}
                  {c.caveats && <div className="muted">Caveat: {c.caveats}</div>}
                </div>
              )) : <p className="muted">{v.memory_status === "recalled" ? "Recalled cases were not cited." : "No historical case used."}</p>}
              {r.no_relevant_history && <div className="banner info" style={{ marginTop: 8 }}>Recalled history was judged not applicable; it was not forced into the analysis.</div>}</div>
          </div>
          <div className="card"><b>Hypotheses (not confirmed causes)</b>
            {r.hypotheses?.map((h, i) => (
              <div key={i} style={{ marginTop: 8 }}>
                <b>{i + 1}.</b> {h.statement} <span className="badge">confidence: {h.confidence} (qualitative)</span> <Refs refs={h.supporting_evidence_refs} index={idx} />
                {h.contradicting_evidence && <div className="muted">Against: {h.contradicting_evidence}</div>}
                {h.missing_evidence && <div className="muted">Would help: {h.missing_evidence}</div>}
              </div>
            ))}
            {r.next_diagnostic_step && <div className="banner info" style={{ marginTop: 10 }}><b>Safest next step:</b> {r.next_diagnostic_step}</div>}</div>
        </>
      )}
      {v.status === "failed" && r.evidence_pack && <div className="card muted">The deterministic evidence pack and any recalled memories are stored with this attempt. Review the Evidence section above to investigate manually.</div>}
      <div className="muted mono" style={{ fontSize: 12 }}>{v.provider}/{v.model} · prompt {v.prompt_version} · {v.llm_calls} LLM call(s) · tokens in/out {v.input_tokens ?? "?"}/{v.output_tokens ?? "?"} · {v.latency_ms ?? "?"} ms · {fmt(v.created_at)}</div>
    </>
  );
}

function RecommendationsSection({ recs: all, reload }: { recs: Recommendation[]; reload: () => void }) {
  const recs = all.filter((r) => r.status !== "superseded");
  const older = all.length - recs.length;
  return (
    <>
      <h2>Recommended next steps</h2>
      <div className="banner info">IncidentIQ never executes anything. These are suggestions for a human to carry out.</div>
      {recs.length === 0 && <div className="card empty">No recommendations yet.</div>}
      {recs.map((r) => <RecCard key={r.id} r={r} reload={reload} />)}
      {older > 0 && <p className="muted">{older} suggestion{older === 1 ? "" : "s"} from earlier analyses were replaced by the latest investigation.</p>}
    </>
  );
}

function RecCard({ r, reload }: { r: Recommendation; reload: () => void }) {
  const [note, setNote] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const decide = async (d: string) => {
    try { await api.decide(r.id, d, note); setErr(null); reload(); } catch (e) { setErr((e as Error).message); }
  };
  return (
    <div className="card">
      <div className="row spread"><div><RiskBadge v={r.risk} /> <span className="badge">{r.kind}</span> {r.approval_required && <span className="badge warn">approval required</span>}</div>
        <span className={`badge ${r.status === "accepted" ? "ok" : r.status === "rejected" ? "bad" : ""}`}>{r.status}</span></div>
      <p style={{ margin: "8px 0 4px" }}><b>{r.action}</b></p>
      {r.rationale && <div>{r.rationale}</div>}
      {r.expected_signal && <div className="muted">Expected signal: {r.expected_signal}</div>}
      <div className="muted" style={{ fontSize: 13 }}>Risk policy: {r.risk_reasons.join("; ")}</div>
      {r.historical_incidents.length > 0 && <div>Informed by: {r.historical_incidents.map((h) => <span className="ref" key={h}>{h}</span>)}</div>}
      <Refs refs={r.evidence_refs} />
      {r.status === "proposed" || r.status === "deferred" ? (
        <div className="row" style={{ marginTop: 8 }}>
          <input aria-label={`Decision note for: ${r.action}`} placeholder={r.approval_required ? "Approval note (required to accept)" : "Note (optional)"} value={note} onChange={(e) => setNote(e.target.value)} style={{ maxWidth: 360 }} />
          <button onClick={() => decide("accepted")} aria-label={`Accept: ${r.action}`}>Accept</button><button onClick={() => decide("deferred")} aria-label={`Defer: ${r.action}`}>Defer</button><button onClick={() => decide("rejected")} aria-label={`Reject: ${r.action}`}>Reject</button>
        </div>
      ) : r.decision_note ? <div className="muted">Note: {r.decision_note}</div> : null}
      {err && <div className="banner bad" role="alert" style={{ marginTop: 8 }}>{err}</div>}
    </div>
  );
}

function OutcomeSection({ inc, reload }: { inc: IncidentDetail; reload: () => void }) {
  const [f, setF] = useState({ root_cause: "", root_cause_status: "UNKNOWN", verification_method: "", verification_passed: "", feedback: "", applicability: "", verified_by: "" });
  const [actions, setActions] = useState<{ action: string; result: string }[]>([{ action: "", result: "unknown" }]);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    setBusy(true);
    try {
      await api.outcome(inc.id, { ...f, verification_passed: f.verification_passed === "" ? null : f.verification_passed === "yes",
        actions: actions.filter((a) => a.action.trim()) });
      setErr(null); reload();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <>
      <h2>Outcome &amp; verification</h2>
      {inc.outcomes.map((o) => (
        <div className="card" key={o.id}>
          <div className="row"><OutcomeBadge v={o.outcome_status} /><span className="badge">cause: {o.root_cause_status}</span>
            <span className={`badge ${o.retain_status === "retained" ? "ok" : o.retain_status === "failed" ? "bad" : "warn"}`}>memory: {o.retain_status}</span>
            <span className="muted">{fmt(o.created_at)}</span></div>
          <p style={{ margin: "6px 0" }}>{o.root_cause || <i className="muted">No root cause recorded</i>}</p>
          <ul className="tight">{o.actions.map((a, i) => <li key={i}>{a.action} — <b>{a.result}</b></li>)}</ul>
          <div className="muted">Verification: {o.verification_method || "none"}{o.verification_passed !== null && ` (${o.verification_passed ? "passed" : "failed"})`}</div>
          {o.retain_status === "failed" && <div className="banner bad" style={{ marginTop: 6 }}>Not saved to memory: {o.retain_message} <button onClick={async () => { await api.retryRetain(o.id); reload(); }}>Retry</button></div>}
        </div>
      ))}
      <details className="card" open={inc.outcomes.length === 0}>
        <summary><b>Record an outcome</b></summary>
        <div className="banner info" style={{ marginTop: 8 }}>An outcome is labelled <b>VERIFIED</b> only if the cause is confirmed, a verification method is given and it passed. Anything else is saved honestly as UNVERIFIED, PARTIAL or FAILED. Failed attempts are valuable memory too.</div>
        <div className="field"><label htmlFor="rc">Root cause</label><input id="rc" value={f.root_cause} onChange={set("root_cause")} /></div>
        <div className="cols">
          <div className="field"><label htmlFor="rcs">How sure are you?</label><select id="rcs" value={f.root_cause_status} onChange={set("root_cause_status")}><option value="CONFIRMED">Confirmed</option><option value="SUSPECTED">Suspected</option><option value="UNKNOWN">Unknown</option></select></div>
          <div className="field"><label htmlFor="vp">Verification passed?</label><select id="vp" value={f.verification_passed} onChange={set("verification_passed")}><option value="">Not verified</option><option value="yes">Yes</option><option value="no">No</option></select></div>
        </div>
        <div className="field"><label htmlFor="vm">Verification method</label><input id="vm" value={f.verification_method} onChange={set("verification_method")} placeholder="e.g. load test at 2× peak, no timeouts for 30 min" /></div>
        <label>Actions taken</label>
        {actions.map((a, i) => (
          <div className="row" key={i} style={{ marginBottom: 6 }}>
            <input aria-label={`Action ${i + 1}`} style={{ flex: 1 }} value={a.action} onChange={(e) => setActions(actions.map((x, j) => (j === i ? { ...x, action: e.target.value } : x)))} />
            <select aria-label={`Result ${i + 1}`} style={{ width: 120 }} value={a.result} onChange={(e) => setActions(actions.map((x, j) => (j === i ? { ...x, result: e.target.value } : x)))}>{["worked", "failed", "partial", "unknown"].map((s) => <option key={s}>{s}</option>)}</select>
          </div>
        ))}
        <button onClick={() => setActions([...actions, { action: "", result: "unknown" }])}>+ Add action</button>
        <div className="field" style={{ marginTop: 12 }}><label htmlFor="ap">Applies when… (conditions / caveats)</label><input id="ap" value={f.applicability} onChange={set("applicability")} /></div>
        <div className="cols"><div className="field"><label htmlFor="fb">Feedback on the AI analysis</label><input id="fb" value={f.feedback} onChange={set("feedback")} /></div>
          <div className="field"><label htmlFor="vb">Verified by</label><input id="vb" value={f.verified_by} onChange={set("verified_by")} /></div></div>
        {err && <div className="banner bad" role="alert">{err}</div>}
        <button className="primary" onClick={submit} disabled={busy}>{busy ? "Saving…" : "Save outcome & retain to memory"}</button>
      </details>
    </>
  );
}
