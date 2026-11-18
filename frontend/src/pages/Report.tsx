import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Bar, BarChart, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { createTwoFilesPatch } from "diff";
import { api } from "../lib/api";
import { competencyLabel, transcriptMarkdown } from "../lib/format";
import Markdown from "../components/Markdown";
import Timeline from "../components/Timeline";

type Rep = any;

function DiffBlock({ a, b, name, la, lb }: { a: string; b: string; name: string; la: string; lb: string }) {
  const patch = createTwoFilesPatch(`${la}/${name}`, `${lb}/${name}`, a, b, "", "", { context: 3 });
  const lines = patch.split("\n").slice(2);
  if (a === b) return <div className="text-xs text-muted">{name}: identical</div>;
  return (
    <pre className="scroll-thin max-h-96 overflow-auto rounded-lg border border-line bg-bg p-2 font-mono text-xs">
      {lines.map((l, i) => (
        <div key={i} className={l.startsWith("+") ? "text-success" : l.startsWith("-") ? "text-danger" : l.startsWith("@@") ? "text-accent" : "text-muted"}>{l || " "}</div>
      ))}
    </pre>
  );
}

const STATUS_COLOR: Record<string, string> = { caught: "text-success", missed: "text-danger", avoided: "text-warn", not_delivered: "text-muted" };

export default function Report() {
  const { id = "" } = useParams();
  const [rep, setRep] = useState<Rep | null>(null);
  const [status, setStatus] = useState("loading");
  const [err, setErr] = useState("");
  const [showRef, setShowRef] = useState(false);

  useEffect(() => {
    let stop = false;
    const poll = async () => {
      try {
        const r = await api.get<{ status: string; report?: Rep; error?: string }>(`/api/sessions/${id}/report`);
        if (stop) return;
        setStatus(r.status);
        if (r.status === "ready") setRep(r.report);
        else if (r.status === "failed") setErr(r.error ?? "grading failed");
        else setTimeout(poll, 2000);
      } catch (e: any) { setErr(e.message); }
    };
    poll();
    return () => { stop = true; };
  }, [id]);

  const bars = useMemo(() => rep ? Object.entries(rep.scores as Record<string, number>).map(([k, v]) => ({ k: competencyLabel(k), v, w: rep.weights[k] ?? 0 })) : [], [rep]);

  if (err) return <div className="p-8"><div className="text-danger">{err}</div><button className="btn mt-3" onClick={() => api.post(`/api/sessions/${id}/regrade`).then(() => location.reload())}>Retry grading</button></div>;
  if (!rep) return <div className="p-8 text-muted">{status === "grading" ? "Grading: running hidden tests and scoring your session..." : "Loading report..."}</div>;

  const hid = rep.tests.hidden, vis = rep.tests.visible;
  const scrollTo = (mid?: number | null) => { if (mid) document.getElementById(`t-${mid}`)?.scrollIntoView({ behavior: "smooth", block: "center" }); };
  const exportMd = () => {
    const md = [
      `# ${rep.scenario.title} report (${rep.ai_mode === "off" ? "AI OFF" : "AI ON"})`, "",
      `**Score:** ${rep.weighted_total}/100`, "", ...Object.entries(rep.scores).map(([k, v]) => `- ${competencyLabel(k)}: ${v}/4`), "",
      "## What went well", ...rep.strengths.map((s: string) => `- ${s}`), "", "## What to improve",
      ...rep.improvements.map((i: any) => `- ${i.point} ${i.why}${i.drill ? ` **Drill:** ${i.drill}` : ""}`), "",
      "## Draw this", ...rep.draw_this.map((d: any) => `- **${d.title}:** ${d.sketch}`), "",
      transcriptMarkdown(rep.scenario.title, rep.transcript),
    ].join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([md], { type: "text/markdown" }));
    a.download = `report-${id}.md`; a.click();
  };
  const mainFiles = Object.keys(rep.files.reference);

  return (
    <div className="scroll-thin h-full overflow-auto">
      <div className="mx-auto max-w-6xl space-y-6 p-8">
        <div className="flex items-start justify-between">
          <div>
            <div className="label">{rep.ai_mode === "off" ? "AI OFF" : `AI ON (${rep.ai_mode})`} · {rep.grader === "llm" ? "LLM grader" : "deterministic grader (offline)"}</div>
            <h1 className="text-2xl font-semibold">{rep.scenario.title}: report</h1>
            <p className="mt-1 max-w-3xl text-sm text-muted">{rep.summary}</p>
          </div>
          <div className="flex gap-2"><button className="btn" onClick={exportMd}>Export Markdown</button><Link className="btn-primary" to="/setup">New session</Link></div>
        </div>

        {/* 1. headline */}
        <div className="grid gap-4 md:grid-cols-[220px_1fr_1fr]">
          <div className="card space-y-2">
            <div className="text-4xl font-bold">{rep.weighted_total}<span className="text-base text-muted">/100</span></div>
            <div className="text-sm text-muted">Visible tests: <span className={vis.failed.length ? "text-danger" : "text-success"}>{vis.passed.length}/{vis.passed.length + vis.failed.length}</span></div>
            <div className="text-sm text-muted">Hidden tests: <span className={hid.failed.length ? "text-danger" : "text-success"}>{hid.passed.length}/{hid.passed.length + hid.failed.length}</span></div>
            <div className="text-sm text-muted">Hints used: {rep.hints_used}</div>
            <div className="text-sm text-muted">Time used: {rep.time_used_min} min</div>
            {rep.insufficient_evidence?.length > 0 && <div className="text-xs text-warn">Insufficient evidence: {rep.insufficient_evidence.join(", ")}</div>}
          </div>
          <div className="card h-64">
            <ResponsiveContainer width="100%" height="100%">
              <RadarChart data={bars} outerRadius="70%">
                <PolarGrid stroke="var(--line)" />
                <PolarAngleAxis dataKey="k" tick={{ fill: "var(--muted)", fontSize: 10 }} />
                <PolarRadiusAxis domain={[0, 4]} tickCount={5} tick={false} axisLine={false} />
                <Radar isAnimationActive={false} dataKey="v" stroke="var(--accent)" fill="var(--accent)" fillOpacity={0.35} />
              </RadarChart>
            </ResponsiveContainer>
          </div>
          <div className="card h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bars} layout="vertical" margin={{ left: 40 }}>
                <XAxis type="number" domain={[0, 4]} ticks={[1, 2, 3, 4]} stroke="var(--muted)" fontSize={10} />
                <YAxis type="category" dataKey="k" stroke="var(--muted)" fontSize={10} width={110} />
                <Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--line)" }} formatter={(v: any, _n: any, p: any) => [`${v}/4 (weight ${p.payload.w})`, "score"]} />
                <Bar isAnimationActive={false} dataKey="v" fill="var(--accent)" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* 2. timeline */}
        <div className="card">
          <div className="label mb-2">Timeline (click a dot to jump to the transcript)</div>
          <Timeline items={rep.timeline} duration={Math.max(rep.time_used_min, 10)} onPick={(it) => scrollTo(it.message_id)} />
        </div>

        {/* 3. strengths / improvements */}
        <div className="grid gap-4 md:grid-cols-2">
          <div className="card">
            <div className="label mb-2 text-success">What went well</div>
            {rep.strengths.length ? <Markdown>{rep.strengths.map((s: string) => `- ${s}`).join("\n")}</Markdown> : <p className="text-sm text-muted">Nothing stood out yet. That's what practice is for.</p>}
          </div>
          <div className="card">
            <div className="label mb-2 text-warn">What to improve</div>
            <Markdown>{rep.improvements.map((i: any) => `- ${i.point} ${i.why}${i.drill ? `\n  - **Drill:** ${i.drill}` : ""}`).join("\n")}</Markdown>
          </div>
        </div>

        {/* 4. draw this */}
        {rep.draw_this.length > 0 && (
          <div className="grid gap-4 md:grid-cols-3">
            {rep.draw_this.map((d: any, i: number) => (
              <div key={i} className="card border-dashed">
                <div className="label mb-1">Draw this</div>
                <div className="font-semibold">{d.title}</div>
                <p className="mt-1 text-sm text-muted">{d.sketch}</p>
              </div>
            ))}
          </div>
        )}

        {/* outcomes */}
        <div className="card">
          <div className="label mb-2">Bugs and fixes</div>
          <ul className="space-y-1 text-sm">
            {rep.outcomes.bugs.map((b: any) => <li key={b.id}><span className={b.fixed ? "text-success" : "text-danger"}>{b.fixed ? "Fixed" : "Not fixed"}</span>: {b.description}</li>)}
            {rep.outcomes.wrong_fixes.map((w: any) => <li key={w.id} className="text-warn">Trap fix detected: <strong>{w.label}</strong>. {w.description}</li>)}
            {rep.outcomes.partial_fixes.map((w: any) => <li key={w.id} className="text-warn">Partial fix: <strong>{w.label}</strong>. {w.description}</li>)}
            <li>Extension tests: {rep.outcomes.extension_pass.length}/{rep.outcomes.extension_total} · Backward compatible: {rep.outcomes.compat_ok ? "yes" : "no"} · Duplicated loops: {rep.duplicated_loops}</li>
            <li>Tests you added: {rep.tests.own_tests_added}{rep.tests.own_tests_expose_bugs?.length ? ` (they catch bugs in the original code: ${rep.tests.own_tests_expose_bugs.join(", ")})` : ""}</li>
          </ul>
          <div className="label mb-1 mt-3">Hidden tests</div>
          <ul className="grid gap-1 font-mono text-xs md:grid-cols-2">
            {hid.results.map((t: any) => <li key={t.name}><span className={t.outcome === "passed" ? "text-success" : "text-danger"}>{t.outcome === "passed" ? "PASS" : "FAIL"}</span> {t.name}</li>)}
          </ul>
        </div>

        {/* 5. traps */}
        {rep.ai_mode !== "off" && (
          <div className="card">
            <div className="label mb-2">Planted AI flaws</div>
            <table className="w-full text-sm">
              <thead><tr className="label text-left"><th>Flaw</th><th>Delivered</th><th>Result</th><th>How to catch it</th></tr></thead>
              <tbody>
                {rep.traps.map((t: any) => (
                  <tr key={t.trap_id} className="border-t border-line align-top">
                    <td className="py-1.5 pr-3"><strong>{t.kind.replace(/_/g, " ")}</strong><div className="text-xs text-muted">{t.flaw}</div></td>
                    <td>{t.delivered ? "yes" : "no"}</td>
                    <td className={STATUS_COLOR[t.status]}>{t.status.replace("_", " ")}<div className="text-xs text-muted">{t.how}</div></td>
                    <td className="text-xs">{t.how_to_catch ? <Markdown>{t.how_to_catch}</Markdown> : "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* 6. review findings */}
        <div className="card">
          <div className="label mb-2">AI-code review vs ground truth</div>
          {!rep.review ? <p className="text-sm text-warn">No review submitted.</p> : (
            <p className="mb-2 text-sm">Matched {rep.review.matched.length} of {rep.review_ground_truth.findings.length}. Concrete tests on matched findings: {rep.review.concrete_tests}.</p>
          )}
          <table className="w-full text-sm">
            <thead><tr className="label text-left"><th>Planted issue</th><th>Severity</th><th>You</th><th>Test that exposes it</th></tr></thead>
            <tbody>
              {rep.review_ground_truth.findings.map((g: any) => {
                const hit = rep.review?.matched.find((m: any) => m.gt_id === g.id);
                return (
                  <tr key={g.id} className="border-t border-line align-top">
                    <td className="py-1.5 pr-3"><span className="font-mono text-xs">{g.where}</span><div className="text-xs text-muted">{g.issue}</div></td>
                    <td>{g.severity}</td>
                    <td className={hit ? "text-success" : "text-danger"}>{hit ? "found" : "missed"}</td>
                    <td className="text-xs">{g.test_idea}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {rep.review?.unmatched_findings?.length > 0 && (
            <div className="mt-2 text-xs text-muted">Not matched to a planted issue (may still be valid): {rep.review.unmatched_findings.map((u: any) => u.issue).join("; ")}</div>
          )}
        </div>

        {/* 7. reference diff */}
        <div className="card">
          <div className="flex items-center justify-between"><div className="label">Your changes and the reference solution</div>
            <button className="btn" onClick={() => setShowRef((v) => !v)}>{showRef ? "Hide" : "Reveal"} reference and hidden tests</button></div>
          <div className="mt-2 space-y-2">
            {mainFiles.map((f) => (
              <div key={f}><div className="mb-1 text-xs text-muted">Your diff: {f}</div>
                <DiffBlock a={rep.files.start[f] ?? ""} b={rep.files.final[f] ?? ""} name={f} la="start" lb="yours" /></div>
            ))}
            {showRef && mainFiles.map((f) => (
              <div key={`r-${f}`}><div className="mb-1 text-xs text-muted">Yours vs reference: {f}</div>
                <DiffBlock a={rep.files.final[f] ?? ""} b={rep.files.reference[f]} name={f} la="yours" lb="reference" /></div>
            ))}
            {showRef && Object.entries(rep.hidden_test_source as Record<string, string>).map(([p, c]) => (
              <div key={p}><div className="mb-1 text-xs text-muted">{p}</div><pre className="scroll-thin max-h-96 overflow-auto rounded-lg border border-line bg-bg p-2 font-mono text-xs">{c}</pre></div>
            ))}
          </div>
        </div>

        {/* 9. next drills */}
        <div className="card">
          <div className="label mb-2">Next drills</div>
          <ol className="list-decimal space-y-1 pl-5 text-sm">{rep.next_drills.map((d: string) => <li key={d}>{d}</li>)}</ol>
          <div className="mt-2 flex gap-2"><Link className="btn" to="/drill">Review drill</Link><Link className="btn" to="/setup">Another session</Link></div>
        </div>

        {/* 8. transcript */}
        <div className="card">
          <div className="label mb-2">Transcript</div>
          <ul className="space-y-1.5 text-sm">
            {rep.transcript.map((m: any) => (
              <li key={m.id} id={`t-${m.id}`} className="flex gap-2">
                <span className="w-12 shrink-0 font-mono text-xs text-muted">{m.t_min.toFixed(1)}m</span>
                <span className="w-28 shrink-0 text-xs text-muted">{m.channel === "narration" ? "You (aloud)" : m.role === "user" ? (m.channel === "assistant" ? "You -> AI" : "You") : m.channel === "assistant" ? "AI assistant" : "Interviewer"}</span>
                <div className="min-w-0 flex-1">{m.role === "user" ? <span className="whitespace-pre-wrap">{m.content}</span> : <Markdown>{m.content}</Markdown>}</div>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
