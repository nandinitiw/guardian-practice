import { useEffect, useState } from "react";
import { api, logEvent, type Finding } from "../lib/api";
import Markdown from "./Markdown";

const EMPTY: Finding = { issue: "", location: "", severity: "medium", impact: "", test: "", fix: "" };

type Props = {
  sid: string;
  unlocked: boolean;
  locked: boolean;
  onStartEarly?: () => void;
  // drill mode: supply artifact and a submit handler; no session calls
  artifact?: string;
  onSubmit?: (findings: Finding[], overall: string) => Promise<void>;
  compact?: boolean;
};

export default function ReviewPanel({ sid, unlocked, locked, onStartEarly, artifact: given, onSubmit, compact }: Props) {
  const [artifact, setArtifact] = useState(given ?? "");
  const [hypo, setHypo] = useState(false);
  const [rows, setRows] = useState<Finding[]>([{ ...EMPTY }]);
  const [overall, setOverall] = useState("");
  const [status, setStatus] = useState("");

  useEffect(() => {
    if (given !== undefined) { setArtifact(given); return; }
    if (!unlocked) return;
    api.get<{ artifact: string; hypothetical: boolean }>(`/api/sessions/${sid}/review_artifact`)
      .then((r) => { setArtifact(r.artifact); setHypo(r.hypothetical); }).catch(() => undefined);
  }, [sid, unlocked, given]);

  const set = (i: number, k: keyof Finding, v: string) => setRows((rs) => rs.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
  const add = () => { setRows((rs) => [...rs, { ...EMPTY }]); if (sid) logEvent(sid, "review_finding_added", { n: rows.length + 1 }); };

  async function submit() {
    const findings = rows.filter((r) => r.issue.trim() || r.test.trim());
    setStatus("Saving...");
    try {
      if (onSubmit) await onSubmit(findings, overall);
      else await api.post(`/api/sessions/${sid}/review`, { findings, overall, final: true });
      setStatus(`Submitted ${findings.length} finding(s).`);
    } catch (e: any) { setStatus(e.message); }
  }

  if (!unlocked && given === undefined) {
    return (
      <div className="space-y-3 p-4 text-sm text-muted">
        <p>The interviewer will pause you to review an AI-suggested change during the review phase.</p>
        {onStartEarly && !locked && <button className="btn" onClick={onStartEarly}>I've finished the extension: start the review now</button>}
      </div>
    );
  }
  return (
    <div className="scroll-thin h-full space-y-3 overflow-auto p-3">
      {hypo && <div className="text-xs text-muted">Hypothetical AI-generated snippet (AI is off in this session).</div>}
      <div className="rounded-lg border border-warn/40 p-2"><Markdown>{artifact}</Markdown></div>
      <div className="label">Findings: issue, location, severity, impact, and the test that exposes it</div>
      {rows.map((r, i) => (
        <div key={i} className="space-y-1.5 rounded-lg border border-line bg-panel2 p-2">
          <div className={`grid gap-1.5 ${compact ? "grid-cols-1" : "grid-cols-[1fr_140px_110px]"}`}>
            <input className="input" placeholder="Issue" value={r.issue} onChange={(e) => set(i, "issue", e.target.value)} aria-label="Issue" />
            <input className="input font-mono" placeholder="Location (line / function)" value={r.location} onChange={(e) => set(i, "location", e.target.value)} aria-label="Location" />
            <select className="input" value={r.severity} onChange={(e) => set(i, "severity", e.target.value)} aria-label="Severity">
              {["low", "medium", "high", "critical"].map((s) => <option key={s}>{s}</option>)}
            </select>
          </div>
          <input className="input" placeholder="Production impact (data leak, compliance, availability...)" value={r.impact} onChange={(e) => set(i, "impact", e.target.value)} aria-label="Impact" />
          <textarea className="input h-14 font-mono text-xs" placeholder="Test to expose it: exact input -> expected result" value={r.test} onChange={(e) => set(i, "test", e.target.value)} aria-label="Test" />
          <input className="input" placeholder="Fix (optional)" value={r.fix} onChange={(e) => set(i, "fix", e.target.value)} aria-label="Fix" />
          {rows.length > 1 && <button className="btn-ghost" onClick={() => setRows((rs) => rs.filter((_, j) => j !== i))}>Remove</button>}
        </div>
      ))}
      <button className="btn" onClick={add} disabled={locked}>+ Add finding</button>
      <textarea className="input h-16" placeholder="Overall review: would you merge this? What must change first?" value={overall} onChange={(e) => setOverall(e.target.value)} aria-label="Overall review" />
      <div className="flex items-center gap-2">
        <button className="btn-primary" onClick={submit} disabled={locked}>Submit review</button>
        <span className="text-xs text-muted">{status}</span>
      </div>
    </div>
  );
}
