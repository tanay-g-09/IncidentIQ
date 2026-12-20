export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** FastAPI validation errors arrive as [{loc, msg}]; show them as readable sentences. */
function describe(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => `${Array.isArray(d?.loc) ? d.loc.filter((x: unknown) => x !== "body").join(".") + ": " : ""}${d?.msg ?? "invalid"}`).join("; ");
  }
  return fallback;
}

async function req<T>(path: string, init?: RequestInit, timeoutMs = 30_000): Promise<T> {
  let res: Response;
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    res = await fetch(path, { headers: { "Content-Type": "application/json" }, signal: ctl.signal, ...init });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw new ApiError(0, "The request timed out. Check the server and try again.");
    throw new ApiError(0, "Cannot reach the IncidentIQ API. Is the backend running?");
  } finally {
    clearTimeout(timer);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = describe((await res.json()).detail, res.statusText); } catch { /* ignore */ }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

const post = <T,>(p: string, body?: unknown, timeoutMs?: number) =>
  req<T>(p, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) }, timeoutMs);

export type Ref = { evidence_id: string; line_start: number; line_end: number };
export type Incident = {
  id: string; ref: string; title: string; description: string; severity: string; category: string;
  environment: string; service: string; status: string; simulated: boolean; created_at: string;
  resolved_at: string | null; allowed_transitions: string[];
};
export type Group = { signature: string; count: number; first_line: number; last_line: number; level: string; excerpt: string; first_ts: string | null; last_ts: string | null };
export type Evidence = {
  id: string; source: string; checksum: string; redaction_count: number; line_count: number; groups: Group[];
  summary: { total_lines: number; level_counts: Record<string, number>; time_range: (string | null)[]; omitted_groups: number; omitted_lines: number; injection_like_lines: number[] };
};
export type Recommendation = {
  id: string; action: string; kind: string; rationale: string; expected_signal: string; evidence_refs: Ref[];
  historical_incidents: string[]; risk: "low" | "medium" | "high"; risk_reasons: string[]; approval_required: boolean;
  status: string; decision_note: string | null;
};
export type Comparison = { memory_id: string; incident_ref: string | null; relevant: boolean; why: string; similarities: string[]; differences: string[]; outcome_status: string; caveats: string };
export type Investigation = {
  id: string; status: string; reused?: boolean; error: string | null; provider: string; model: string; prompt_version: string;
  memory_status: string; memory_message: string; warnings: string[]; created_at: string;
  input_tokens: number | null; output_tokens: number | null; llm_calls: number; llm_retries: number; latency_ms: number | null;
  truncation: { omitted_groups?: number; details?: string[] };
  result: {
    summary?: string; affected_components?: string[]; observations?: { statement: string; evidence_refs: Ref[] }[];
    hypotheses?: { statement: string; confidence: string; supporting_evidence_refs: Ref[]; contradicting_evidence: string; missing_evidence: string }[];
    historical_comparisons?: Comparison[]; missing_information?: string[]; next_diagnostic_step?: string;
    no_relevant_history?: boolean; evidence_pack?: unknown; evidence_index?: Record<string, { evidence_id: string; source: string }>;
    memories?: { id: string; source_incident: string | null; outcome_status: string; facts: string[] }[];
  };
};
export type Outcome = {
  id: string; root_cause: string; root_cause_status: string; actions: { action: string; result: string }[];
  verification_method: string; verification_passed: boolean | null; feedback: string; outcome_status: string;
  retain_status: string; retain_message: string; created_at: string; verified_by: string;
};
export type IncidentDetail = Incident & {
  evidence: Evidence[]; investigations: Investigation[]; recommendations: Recommendation[]; outcomes: Outcome[];
  audit: { actor: string; action: string; meta: Record<string, unknown>; created_at: string }[];
};
export type Overview = {
  sample: { incidents: number; date_range: string[] | null };
  incidents: { total: number; open: number; critical_open: number; by_status: Record<string, number>; by_severity: Record<string, number>; by_category: Record<string, number> };
  resolution: { resolved_count: number; mean_hours_to_resolve: number | null };
  recommendations: Record<string, number>;
  outcomes: Record<string, number>;
  investigations: { total: number; completed: number; failed: number; memory_status: Record<string, number>; avg_tokens: number | null; avg_latency_ms: number | null; avg_llm_calls: number | null };
};
export type Pattern = { service: string; category: string; count: number; confidence: string; incident_refs: string[]; verified_root_causes: string[]; date_range: string[] };
export type MemoryGroup = { source_incident_ref: string | null; outcome_status: string; texts: string[]; score: number | null; recorded_at: string | null };
export type Status = {
  llm: { provider: string; model: string; configured: boolean };
  memory: { state: string; message: string; url: string; bank: string };
  limits: Record<string, number>; privacy: string;
};

export const api = {
  overview: () => req<Overview>("/api/analytics/overview"),
  patterns: () => req<{ sample_size: number; patterns: Pattern[]; note: string }>("/api/patterns"),
  status: () => req<Status>("/api/settings/status"),
  incidents: (qs: string) => req<{ items: Incident[]; total: number; page: number; page_size: number }>(`/api/incidents?${qs}`),
  incident: (id: string) => req<IncidentDetail>(`/api/incidents/${id}`),
  create: (b: unknown) => post<Incident>("/api/incidents", b),
  transition: (id: string, target: string, reason?: string) => post<Incident>(`/api/incidents/${id}/transition`, { target, reason }),
  addEvidence: (id: string, b: unknown) => post(`/api/incidents/${id}/evidence`, b),
  investigate: (id: string, force = false) => post<Investigation>(`/api/incidents/${id}/investigations${force ? "?force=true" : ""}`, undefined, 150_000),
  decide: (rid: string, decision: string, note: string) => post<Recommendation>(`/api/recommendations/${rid}/decision`, { decision, note }),
  outcome: (id: string, b: unknown) => post<Outcome>(`/api/incidents/${id}/outcome`, b),
  retryRetain: (oid: string) => post<Outcome>(`/api/outcomes/${oid}/retain`),
  memorySearch: (q: string) => req<{ state: string; message: string; results: MemoryGroup[] }>(`/api/memory/search?q=${encodeURIComponent(q)}`),
  reflect: (query: string) => post<{ state: string; text: string | null; message?: string }>("/api/memory/reflect", { query }),
};
