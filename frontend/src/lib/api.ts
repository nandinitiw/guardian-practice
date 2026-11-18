export type Msg = { id: number; ts: number; channel: string; role: string; content: string };
export type SFile = { path: string; content: string; readonly: boolean };
export type Phase = { id: string; title: string; start_min: number; end_min: number };
export type ScenarioPublic = {
  id: string; title: string; difficulty: number; tags: string[]; est_minutes: number;
  question_type: string; brief: string; business_rules_file: string; entry_file?: string;
  phases: { id: string; title: string; target_minutes: [number, number] }[];
};
export type SessionState = {
  id: string; scenario: ScenarioPublic; ai_mode: "off" | "guarded" | "unguarded"; question_type: string;
  trap_policy: string; strictness: string; duration_min: number; started_at: number; ended_at: number | null;
  status: string; phase: string; phase_index: number; phases: Phase[]; remaining_sec: number; server_time: number;
  hint_budget: number; hints_used: number; review_unlocked: boolean; notes: string; scratchpad: string;
  llm_enabled: boolean; cost_usd: number; max_session_usd: number; assistant_modes: string[];
  assistant_models: string[]; messages: Msg[]; files: SFile[]; start_files: Record<string, string>;
};
export type TestResult = { name: string; classname: string; outcome: string; message: string };
export type RunResult = {
  results: TestResult[]; passed: string[]; failed: string[]; exit_code: number; timed_out: boolean;
  collection_error: boolean; stdout: string; duration_sec: number;
};
export type FileRunResult = { exit_code: number; stdout: string; stderr: string; timed_out: boolean };
export type Finding = { issue: string; location: string; severity: string; impact: string; test: string; fix: string };

async function req<T>(method: string, url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    let detail = r.statusText;
    try { detail = (await r.json()).detail ?? detail; } catch { /* ignore */ }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return r.json() as Promise<T>;
}

export const api = {
  get: <T,>(url: string) => req<T>("GET", url),
  post: <T,>(url: string, body?: unknown) => req<T>("POST", url, body ?? {}),
  put: <T,>(url: string, body?: unknown) => req<T>("PUT", url, body ?? {}),
  del: <T,>(url: string) => req<T>("DELETE", url),
};

export function logEvent(sid: string, type: string, payload: Record<string, unknown> = {}) {
  return api.post(`/api/sessions/${sid}/events`, { type, payload }).catch(() => undefined);
}
