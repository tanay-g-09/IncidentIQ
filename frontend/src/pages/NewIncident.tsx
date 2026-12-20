import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { useDocumentTitle } from "../ui";

const MAX_BYTES = 200_000;

export default function NewIncident() {
  useDocumentTitle("New incident");
  const nav = useNavigate();
  const [f, setF] = useState({ title: "", description: "", severity: "medium", category: "application", environment: "staging", service: "", simulated: false });
  const [logs, setLogs] = useState("");
  const [source, setSource] = useState("pasted");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const bytes = new Blob([logs]).size;

  const onFile = async (file?: File) => {
    if (!file) return;
    if (file.size > MAX_BYTES) { setErr(`File is ${file.size} bytes; the limit is ${MAX_BYTES}. Trim it to the relevant window.`); return; }
    setLogs(await file.text()); setSource(file.name); setErr(null);
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setErr(null);
    try {
      const inc = await api.create({ ...f, evidence: logs.trim() ? [{ source, content: logs }] : [] });
      nav(`/incidents/${inc.id}`);
    } catch (ex) { setErr((ex as Error).message); setBusy(false); }
  };

  return (
    <>
      <h1>New incident</h1>
      <p className="sub">Describe what happened and attach the relevant log window. Investigation is started from the incident page.</p>
      <form onSubmit={submit}>
        <div className="card">
          <div className="field"><label htmlFor="t">Title</label><input id="t" required minLength={3} maxLength={200} value={f.title} onChange={set("title")} /></div>
          <div className="cols">
            <div className="field"><label htmlFor="sv">Service / component</label><input id="sv" required value={f.service} onChange={set("service")} placeholder="e.g. orders-api" /></div>
            <div className="field"><label htmlFor="en">Environment</label><select id="en" value={f.environment} onChange={set("environment")}>{["production", "staging", "dev", "test"].map((s) => <option key={s}>{s}</option>)}</select></div>
            <div className="field"><label htmlFor="se">Severity</label><select id="se" value={f.severity} onChange={set("severity")}>{["critical", "high", "medium", "low"].map((s) => <option key={s}>{s}</option>)}</select></div>
            <div className="field"><label htmlFor="ca">Category</label><select id="ca" value={f.category} onChange={set("category")}>{["database", "network", "deployment", "application", "resource", "auth_config", "other"].map((s) => <option key={s}>{s}</option>)}</select></div>
          </div>
          <div className="field"><label htmlFor="d">What are you seeing?</label><textarea id="d" style={{ fontFamily: "inherit", fontSize: 15 }} maxLength={5000} value={f.description} onChange={set("description")} /></div>
          <label style={{ display: "flex", gap: 8, alignItems: "center" }}><input type="checkbox" style={{ width: "auto" }} checked={f.simulated} onChange={(e) => setF({ ...f, simulated: e.target.checked })} /> This is a simulated / test incident</label>
        </div>
        <div className="card">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>Log evidence (optional)</h2>
          <div className="banner info">Data handling: credentials, tokens and key-like strings are redacted before storage and before anything is sent to the model. Raw originals are not kept. Don&apos;t paste customer data. Limit: {MAX_BYTES.toLocaleString()} bytes of text.</div>
          <div className="field"><label htmlFor="file">Upload a text log</label><input id="file" type="file" accept=".log,.txt,.out,text/plain" onChange={(e) => onFile(e.target.files?.[0])} /></div>
          <div className="field"><label htmlFor="logs">…or paste logs</label><textarea id="logs" value={logs} onChange={(e) => { setLogs(e.target.value); setSource("pasted"); }} spellCheck={false} /></div>
          <div className={bytes > MAX_BYTES ? "banner bad" : "muted"}>{bytes.toLocaleString()} / {MAX_BYTES.toLocaleString()} bytes</div>
        </div>
        {err && <div className="banner bad" role="alert">{err}</div>}
        <button className="primary" disabled={busy || bytes > MAX_BYTES}>{busy ? "Creating…" : "Create incident"}</button>
      </form>
    </>
  );
}
