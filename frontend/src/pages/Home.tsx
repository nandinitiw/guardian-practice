import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { competencyLabel, daysUntil, weekdayLabel } from "../lib/format";

type Stats = {
  focus_areas: { id: string; title: string; practice: string }[];
  last_session: (Record<string, number | string | null> & { session_id: string; total: number }) | null;
  streak_days: number; sessions: number; vuln_classes: Record<string, { hit: number; total: number }>;
  competency_avg: Record<string, number>;
};
type Settings = { onsite_date: string; onsite_label: string; llm_enabled: boolean };
const COMPS = ["comprehension", "debugging", "extensibility", "verification", "security_review", "communication", "prompting_strategy", "maintainability"];

export default function Home() {
  const [st, setSt] = useState<Stats | null>(null);
  const [cfg, setCfg] = useState<Settings | null>(null);
  useEffect(() => {
    api.get<Stats>("/api/stats").then(setSt).catch(() => undefined);
    api.get<Settings>("/api/settings").then(setCfg).catch(() => undefined);
  }, []);
  const days = cfg ? daysUntil(cfg.onsite_date) : NaN;
  const weak = st ? Object.entries(st.vuln_classes).map(([k, v]) => [k, v.total ? v.hit / v.total : 0] as const).sort((a, b) => a[1] - b[1]).slice(0, 4) : [];
  return (
    <div className="mx-auto max-w-5xl space-y-6 p-8">
      {cfg && (
        <div className="flex items-center justify-between rounded-2xl bg-accent px-6 py-4 text-on-accent">
          <div>
            <div className="text-xs font-semibold uppercase tracking-wide opacity-80">Countdown</div>
            <div className="text-xl font-semibold">{cfg.onsite_label}: {weekdayLabel(cfg.onsite_date)}</div>
          </div>
          <div className="text-right">
            <div className="text-3xl font-bold tabular-nums">{Number.isNaN(days) ? "?" : days < 0 ? "done" : days}</div>
            <div className="text-xs opacity-80">{days === 1 ? "day" : "days"} to go</div>
          </div>
        </div>
      )}
      {cfg && !cfg.llm_enabled && (
        <div className="card text-sm text-muted">Offline mode: no <code>ANTHROPIC_API_KEY</code>. The interviewer and assistant use scripted lines and the report uses deterministic scoring.</div>
      )}
      <div className="grid gap-4 md:grid-cols-3">
        <Link to="/setup?ai=off" className="card block hover:border-accent">
          <div className="label">Full session</div><div className="mt-1 text-lg font-semibold">AI OFF, 60 min</div>
          <p className="mt-1 text-sm text-muted">Legacy codebase, live interviewer, embedded AI-code review.</p></Link>
        <Link to="/setup?ai=on" className="card block hover:border-accent">
          <div className="label">Full session</div><div className="mt-1 text-lg font-semibold">AI ON, 60 min</div>
          <p className="mt-1 text-sm text-muted">Fallible assistant, mid-session review interruption.</p></Link>
        <div className="card space-y-2">
          <Link to="/drill" className="block font-semibold hover:text-accent">Review drill (3-5 min reps)</Link>
          <Link to="/behavioral" className="block font-semibold hover:text-accent">Behavioral practice</Link>
          <Link to="/history" className="block font-semibold hover:text-accent">History and progress</Link>
          <div className="text-xs text-muted">Streak: {st?.streak_days ?? 0} day(s) · Sessions: {st?.sessions ?? 0}</div>
        </div>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <div className="card">
          <div className="label mb-2">Focus areas</div>
          <ul className="space-y-2 text-sm">
            {st?.focus_areas.map((f) => (
              <li key={f.id}><strong>{f.title}.</strong> <span className="text-muted">{f.practice}</span></li>
            ))}
          </ul>
        </div>
        <div className="card">
          <div className="label mb-2">Last session scorecard</div>
          {st?.last_session ? (
            <>
              <div className="mb-2 text-2xl font-semibold">{st.last_session.total}<span className="text-sm text-muted">/100</span></div>
              <ul className="grid grid-cols-2 gap-1 text-sm">
                {COMPS.filter((k) => st.last_session![k] != null).map((k) => (
                  <li key={k} className="flex justify-between"><span className="text-muted">{competencyLabel(k)}</span><span>{String(st.last_session![k])}/4</span></li>
                ))}
              </ul>
              <Link to={`/report/${st.last_session.session_id}`} className="mt-2 inline-block text-sm text-accent">Open report</Link>
            </>
          ) : <p className="text-sm text-muted">No graded sessions yet. Start with an AI OFF session on the rate limiter.</p>}
          {weak.length > 0 && (
            <div className="mt-3"><div className="label mb-1">Weakest review classes</div>
              <ul className="text-sm">{weak.map(([k, r]) => <li key={k} className="flex justify-between"><span>{k}</span><span className="text-muted">{Math.round(r * 100)}%</span></li>)}</ul>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
