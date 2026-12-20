import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import type { Ref } from "./api";

/** Data loader that ignores out-of-order responses and updates after unmount. */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const seq = useRef(0);
  const run = useCallback(() => {
    const mine = ++seq.current;
    setLoading(true);
    fn()
      .then((d) => { if (mine === seq.current) { setData(d); setError(null); } })
      .catch((e) => { if (mine === seq.current) setError(e.message); })
      .finally(() => { if (mine === seq.current) setLoading(false); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => { run(); return () => { seq.current++; }; }, [run]);
  return { data, error, loading, reload: run };
}

export function useDebounced<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value);
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t); }, [value, ms]);
  return v;
}

export function useDocumentTitle(title: string) {
  useEffect(() => { document.title = `${title} · IncidentIQ`; }, [title]);
}

export function Async({ loading, error, data, children, retry }: { loading: boolean; error: string | null; data: unknown; children: ReactNode; retry?: () => void }) {
  if (error) return (
    <div className="banner bad" role="alert">{error} {retry && <button onClick={retry}>Retry</button>}</div>
  );
  if (loading && !data) return <div role="status" aria-busy="true" aria-label="Loading">{[1, 2, 3].map((i) => <div className="skeleton" key={i} style={{ width: `${90 - i * 15}%` }} />)}</div>;
  return <>{children}</>;
}

const SEV: Record<string, string> = { critical: "bad", high: "warn", medium: "info", low: "" };
export const SeverityBadge = ({ v }: { v: string }) => <span className={`badge ${SEV[v] ?? ""}`}>{v === "critical" ? "▲ " : ""}{v}</span>;
export const StatusBadge = ({ v }: { v: string }) => <span className={`badge ${v === "RESOLVED" ? "ok" : v === "FAILED" || v === "ESCALATED" ? "bad" : "info"}`}>{v}</span>;
const OUT: Record<string, string> = { VERIFIED: "ok", UNVERIFIED: "warn", PARTIAL: "warn", FAILED: "bad", UNKNOWN: "" };
export const OutcomeBadge = ({ v }: { v: string }) => <span className={`badge ${OUT[v] ?? ""}`}>{v === "VERIFIED" ? "✓ " : v === "FAILED" ? "✗ " : ""}{v}</span>;
const RISK: Record<string, string> = { low: "ok", medium: "warn", high: "bad" };
export const RiskBadge = ({ v }: { v: string }) => <span className={`badge ${RISK[v]}`}>risk: {v}</span>;

export const SrOnly = ({ children }: { children: ReactNode }) => <span className="sr-only">{children}</span>;
export const TableScroll = ({ children, label }: { children: ReactNode; label: string }) => (
  <div className="tscroll" role="region" aria-label={label} tabIndex={0}>{children}</div>
);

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

/** Smoothly counts up to `target` (skipped when the user prefers reduced motion). */
export function useCountUp(target: number | null | undefined, ms = 800) {
  const [v, setV] = useState(0);
  useEffect(() => {
    if (target == null) return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) { setV(target); return; }
    let raf = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / ms);
      setV(target * (1 - Math.pow(1 - t, 3)));
      if (t < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, ms]);
  return target == null ? null : Number.isInteger(target) ? Math.round(v) : Math.round(v * 10) / 10;
}

export function CountTile({ value, label, to }: { value: number | null | undefined; label: string; to?: string }) {
  const n = useCountUp(value);
  // The animated number is hidden from assistive tech; the final value is announced once via the label.
  const body = <><div className="n" aria-hidden="true">{n ?? "—"}</div><div className="l">{label}</div><span className="sr-only">{`: ${value ?? "no data"}`}</span></>;
  // Visible label stays in the accessible name (WCAG 2.5.3); the animated digits are hidden and the final value is read once.
  return to ? <Link to={to} className="card tile link">{body}</Link> : <div className="card tile">{body}</div>;
}
