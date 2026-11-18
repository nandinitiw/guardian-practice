import type { SessionState } from "../lib/api";
import Markdown from "./Markdown";

export default function ProblemStatement({ s, rules }: { s: SessionState; rules: string }) {
  return (
    <div className="scroll-thin h-full space-y-3 overflow-auto p-3">
      <h2 className="font-semibold">{s.scenario.title}</h2>
      <Markdown>{s.scenario.brief}</Markdown>
      <div className="label">Phases</div>
      <ol className="space-y-1 text-xs">
        {s.phases.map((p, i) => (
          <li key={p.id} className={i === s.phase_index && s.phase !== "warmup" ? "text-accent" : "text-muted"}>
            {Math.round(p.start_min)}-{Math.round(p.end_min)} min: {p.title}
          </li>
        ))}
      </ol>
      <div className="label">Business rules ({s.scenario.business_rules_file})</div>
      <div className="rounded-lg border border-line bg-panel2 p-2"><Markdown>{rules}</Markdown></div>
      {s.ai_mode !== "off" && <div className="text-xs text-muted">Tip: tag <code>@problem-statement</code> in the assistant so it sees this.</div>}
    </div>
  );
}
