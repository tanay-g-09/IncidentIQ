import { useCallback, useEffect, useState, type ReactNode } from "react";
import type { Ref } from "./api";

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(() => {
    setLoading(true);
    fn().then((d) => { setData(d); setError(null); }).catch((e) => setError(e.message)).finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(run, [run]);
  return { data, error, loading, reload: run };
}

export function Async({ loading, error, data, children, retry }: { loading: boolean; error: string | null; data: unknown; children: ReactNode; retry?: () => void }) {
  if (error) return (
    <div className="banner bad" role="alert">{error} {retry && <button onClick={retry}>Retry</button>}</div>
  );
  if (loading && !data) return <div aria-busy="true">{[1, 2, 3].map((i) => <div className="skeleton" key={i} style={{ width: `${90 - i * 15}%` }} />)}</div>;
  return <>{children}</>;
}

const SEV: Record<string, string> = { critical: "bad", high: "warn", medium: "info", low: "" };
export const SeverityBadge = ({ v }: { v: string }) => <span className={`badge ${SEV[v] ?? ""}`}>{v === "critical" ? "▲ " : ""}{v}</span>;
export const StatusBadge = ({ v }: { v: string }) => <span className={`badge ${v === "RESOLVED" ? "ok" : v === "FAILED" || v === "ESCALATED" ? "bad" : "info"}`}>{v}</span>;
const OUT: Record<string, string> = { VERIFIED: "ok", UNVERIFIED: "warn", PARTIAL: "warn", FAILED: "bad", UNKNOWN: "" };
export const OutcomeBadge = ({ v }: { v: string }) => <span className={`badge ${OUT[v] ?? ""}`}>{v === "VERIFIED" ? "✓ " : v === "FAILED" ? "✗ " : ""}{v}</span>;
const RISK: Record<string, string> = { low: "ok", medium: "warn", high: "bad" };
export const RiskBadge = ({ v }: { v: string }) => <span className={`badge ${RISK[v]}`}>risk: {v}</span>;

export const fmt = (iso: string | null | undefined) => (iso ? new Date(iso).toLocaleString() : "—");

export function Refs({ refs, index }: { refs: Ref[]; index?: Record<string, { source: string }> }) {
  if (!refs?.length) return null;
  return (
    <span className="row" style={{ gap: 4, display: "inline-flex" }}>
      {refs.map((r, i) => (
        <span className="ref" key={i} title={index?.[r.evidence_id]?.source}>
          {r.evidence_id}:{r.line_start === r.line_end ? r.line_start : `${r.line_start}-${r.line_end}`}
        </span>
      ))}
    </span>
  );
}
