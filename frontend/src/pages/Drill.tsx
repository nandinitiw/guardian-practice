import { useEffect, useRef, useState } from "react";
import { api, type Finding } from "../lib/api";
import { fmtClock } from "../lib/format";
import ReviewPanel from "../components/ReviewPanel";
import Markdown from "../components/Markdown";

type Item = { id: string; title: string; context: string; code: string; n_findings: number };
type Result = {
  matched: { gt_id: string; vuln_class: string; issue: string; test_concrete: boolean }[];
  missed: { gt_id: string; vuln_class: string; severity: string; issue: string; test_idea: string; fix: string }[];
  unmatched_findings: { issue: string }[]; score: number; concrete_tests: number;
};
type Stats = { attempts: number; vuln_classes: Record<string, { hit: number; total: number }> };

export default function Drill() {
  const [item, setItem] = useState<Item | null>(null);
  const [res, setRes] = useState<Result | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [limit, setLimit] = useState(240);
  const [start, setStart] = useState(Date.now());
  const [now, setNow] = useState(Date.now());
  const [k, setK] = useState(0);
  const timer = useRef<number>();

  const load = async () => {
    setRes(null);
    setItem(await api.get<Item>("/api/drills/next"));
    setStart(Date.now()); setK((x) => x + 1);
    setStats(await api.get<Stats>("/api/drills/stats"));
  };
  useEffect(() => { load(); }, []);
  useEffect(() => { timer.current = window.setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(timer.current); }, []);

  const left = limit - (now - start) / 1000;
  async function submit(findings: Finding[]) {
    if (!item) return;
    const r = await api.post<Result>(`/api/drills/${item.id}/attempt`, { findings, seconds: Math.round((Date.now() - start) / 1000) });
    setRes(r);
    setStats(await api.get<Stats>("/api/drills/stats"));
  }
  const classes = stats ? Object.entries(stats.vuln_classes).sort((a, b) => a[1].hit / a[1].total - b[1].hit / b[1].total) : [];

  return (
    <div className="scroll-thin h-full overflow-auto">
      <div className="mx-auto grid max-w-6xl gap-6 p-8 lg:grid-cols-[1fr_260px]">
        <div className="space-y-4">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold">Code Review Drill</h1>
            {!res && <span className={`font-mono text-lg ${left < 30 ? "text-danger" : ""}`}>{left > 0 ? fmtClock(left) : "time!"}</span>}
            <select className="input !w-auto" value={limit} onChange={(e) => { setLimit(Number(e.target.value)); setStart(Date.now()); }} aria-label="Timer">
              {[180, 240, 300].map((s) => <option key={s} value={s}>{s / 60} min</option>)}
            </select>
            <button className="btn ml-auto" onClick={load}>{res ? "Next item" : "Skip"}</button>
          </div>
          {item && (
            <div className="card">
              <div className="label">{item.title}</div>
              <p className="mb-2 text-sm text-muted">{item.context} Find the issues (there are {item.n_findings} planted). For each, give the test that exposes it.</p>
              {!res ? (
                <ReviewPanel key={k} sid="" unlocked locked={false} artifact={"```python\n" + item.code + "```"} compact
                  onSubmit={async (f) => submit(f)} />
              ) : (
                <Markdown>{"```python\n" + item.code + "```"}</Markdown>
              )}
            </div>
          )}
          {res && (
            <div className="card space-y-3">
              <div className="text-xl font-semibold">Score {res.score}/100 <span className="text-sm text-muted">· {res.matched.length} found · {res.missed.length} missed · {res.concrete_tests} concrete tests</span></div>
              {res.matched.map((m) => <div key={m.gt_id} className="text-sm"><span className="text-success">Found</span> <strong>{m.vuln_class.replace(/_/g, " ")}</strong>: {m.issue} {!m.test_concrete && <span className="text-warn">(test idea not concrete: give an input and expected result)</span>}</div>)}
              {res.missed.map((m) => (
                <div key={m.gt_id} className="rounded-lg border border-danger/40 p-2 text-sm">
                  <div><span className="text-danger">Missed</span> <strong>{m.vuln_class.replace(/_/g, " ")}</strong> ({m.severity}): {m.issue}</div>
                  <div className="mt-1"><span className="label">Test you could have written:</span> {m.test_idea}</div>
                  {m.fix && <div className="text-muted"><span className="label">Fix:</span> {m.fix}</div>}
                </div>
              ))}
              {res.unmatched_findings.length > 0 && <div className="text-xs text-muted">Not matched to a planted issue (may still be valid): {res.unmatched_findings.map((u) => u.issue).join("; ")}</div>}
            </div>
          )}
        </div>
        <aside className="card h-fit">
          <div className="label mb-2">Hit rate by class</div>
          {!classes.length && <p className="text-sm text-muted">Do a few reps to see weak classes.</p>}
          <ul className="space-y-1.5 text-sm">
            {classes.map(([c, v]) => (
              <li key={c}>
                <div className="flex justify-between"><span>{c.replace(/_/g, " ")}</span><span className="text-muted">{v.hit}/{v.total}</span></div>
                <div className="h-1.5 rounded bg-bg"><div className="h-full rounded" style={{ width: `${(v.hit / v.total) * 100}%`, background: v.hit / v.total < 0.5 ? "var(--danger)" : "var(--success)" }} /></div>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-muted">Missed items come back sooner.</p>
        </aside>
      </div>
    </div>
  );
}
