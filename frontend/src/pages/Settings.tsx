import { api } from "../api";
import { Async, useDocumentTitle, useAsync } from "../ui";

export default function Settings() {
  useDocumentTitle("Settings");
  const s = useAsync(api.status);
  const d = s.data;
  return (
    <>
      <h1>Settings</h1>
      <p className="sub">Read-only status. Configuration lives in environment variables (see .env.example); secrets never reach the browser.</p>
      <Async {...s} retry={s.reload}>
        {d && (
          <>
            <div className="card"><b>LLM provider</b>
              <div>{d.llm.provider} · {d.llm.model} · <span className={`badge ${d.llm.configured ? "ok" : "warn"}`}>{d.llm.configured ? "key configured" : "no key configured"}</span></div></div>
            <div className="card"><b>Memory (Hindsight)</b>
              <div>{d.memory.url} · bank <span className="ref">{d.memory.bank}</span> · <span className={`badge ${d.memory.state === "up" ? "ok" : "bad"}`}>{d.memory.state}</span> {d.memory.message}</div></div>
            <div className="card"><b>Limits</b><ul className="tight">{Object.entries(d.limits).map(([k, v]) => <li key={k}>{k}: {v.toLocaleString()}</li>)}</ul></div>
            <div className="card"><b>Privacy</b><p style={{ margin: "4px 0" }}>{d.privacy}</p></div>
          </>
        )}
      </Async>
    </>
  );
}
