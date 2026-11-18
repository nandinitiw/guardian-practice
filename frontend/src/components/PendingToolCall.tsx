import { useState } from "react";
import { api, type RunResult } from "../lib/api";

export type Pending = { id: string; action: string; kind: string; path?: string; rationale: string };
export type Hunk = { index: number; old_start: number; context_before: string[]; old_lines: string[]; new_lines: string[]; context_after: string[] };

type Props = {
  sid: string;
  p: Pending;
  beforeAllow: () => Promise<void>;
  onDone: (id: string) => void;
  onFileUpdated: (path: string, content: string) => void;
  onTestResult: (r: RunResult) => void;
};

export default function PendingToolCall({ sid, p, beforeAllow, onDone, onFileUpdated, onTestResult }: Props) {
  const [stage, setStage] = useState<"pending" | "review" | "done">("pending");
  const [hunks, setHunks] = useState<Hunk[]>([]);
  const [proposal, setProposal] = useState("");
  const [choice, setChoice] = useState<Record<number, "accept" | "reject" | undefined>>({});
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  async function decide(decision: "allow" | "cancel") {
    setBusy(true);
    try {
      if (decision === "allow") await beforeAllow();
      const r = await api.post<any>(`/api/sessions/${sid}/assistant/tool`, { pending_id: p.id, decision });
      if (decision === "cancel") { setMsg("Cancelled."); setStage("done"); onDone(p.id); }
      else if (r.kind === "run_tests") {
        onTestResult(r.result);
        setMsg(`Ran tests: ${r.result.passed.length} passed, ${r.result.failed.length} failed.`);
        setStage("done"); onDone(p.id);
      } else { setHunks(r.hunks); setProposal(r.proposal_id); setStage("review"); }
    } catch (e: any) { setMsg(e.message); }
    setBusy(false);
  }

  async function apply() {
    setBusy(true);
    try {
      const decisions = hunks.map((h) => ({ hunk: h.index, decision: choice[h.index] === "accept" ? "accept" : "reject" }));
      const r = await api.post<{ path: string; content: string; applied: number; rejected: number }>(
        `/api/sessions/${sid}/assistant/hunks`, { proposal_id: proposal, decisions });
      if (r.applied) onFileUpdated(r.path, r.content);
      setMsg(`Applied ${r.applied} hunk(s), rejected ${r.rejected}.`);
      setStage("done"); onDone(p.id);
    } catch (e: any) { setMsg(e.message); }
    setBusy(false);
  }

  const undecided = hunks.filter((h) => !choice[h.index]).length;
  return (
    <div className="rounded-xl border border-warn/50 bg-panel2 p-2 text-sm">
      <div className="flex items-center gap-2">
        <span className="label text-warn">{stage === "review" ? "Review changes" : stage === "done" ? "Tool call" : "Pending tool call"}</span>
        <span className="font-mono text-xs">{p.action}</span>
      </div>
      {p.rationale && stage === "pending" && <div className="mt-1 text-xs text-muted">{p.rationale}</div>}
      {stage === "pending" && (
        <div className="mt-2 flex gap-2">
          <button className="btn-primary" disabled={busy} onClick={() => decide("allow")}>Allow</button>
          <button className="btn" disabled={busy} onClick={() => decide("cancel")}>Cancel</button>
        </div>
      )}
      {stage === "review" && (
        <div className="mt-2 space-y-2">
          {hunks.map((h) => (
            <div key={h.index} className="overflow-hidden rounded-lg border border-line">
              <div className="flex items-center justify-between bg-bg px-2 py-1 text-[11px] text-muted">
                <span>{p.path}:{h.old_start}</span>
                <span className="flex gap-1">
                  <button className={`chip ${choice[h.index] === "accept" ? "chip-on" : ""}`} onClick={() => setChoice((c) => ({ ...c, [h.index]: "accept" }))}>Accept</button>
                  <button className={`chip ${choice[h.index] === "reject" ? "chip-on" : ""}`} onClick={() => setChoice((c) => ({ ...c, [h.index]: "reject" }))}>Reject</button>
                </span>
              </div>
              <pre className="scroll-thin max-h-60 overflow-auto p-2 font-mono text-[11px] leading-snug">
                {h.context_before.map((l, i) => <div key={`b${i}`} className="text-muted">{"  " + l}</div>)}
                {h.old_lines.map((l, i) => <div key={`o${i}`} className="text-danger">{"- " + l}</div>)}
                {h.new_lines.map((l, i) => <div key={`n${i}`} className="text-success">{"+ " + l}</div>)}
                {h.context_after.map((l, i) => <div key={`a${i}`} className="text-muted">{"  " + l}</div>)}
              </pre>
            </div>
          ))}
          <div className="flex items-center gap-2">
            <button className="btn-primary" disabled={busy || undecided > 0} onClick={apply}>Apply decisions</button>
            {undecided > 0 && <span className="text-xs text-muted">Decide every hunk ({undecided} left). Nothing applies without Accept.</span>}
          </div>
        </div>
      )}
      {msg && <div className="mt-1 text-xs text-muted">{msg}</div>}
    </div>
  );
}
