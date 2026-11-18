import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, type ScenarioPublic } from "../lib/api";

type Opt = [string, string, string?];
function Radio({ label, value, set, opts }: { label: string; value: string; set: (v: string) => void; opts: Opt[] }) {
  return (
    <fieldset className="space-y-1.5">
      <legend className="label mb-1">{label}</legend>
      <div className="flex flex-wrap gap-2">
        {opts.map(([v, l, hint]) => (
          <button type="button" key={v} onClick={() => set(v)} title={hint}
            className={`rounded-lg border px-3 py-1.5 text-sm ${value === v ? "border-accent bg-accent text-on-accent" : "border-line text-muted hover:text-fg"}`}>{l}</button>
        ))}
      </div>
    </fieldset>
  );
}

export default function Setup() {
  const [params] = useSearchParams();
  const nav = useNavigate();
  const [scenarios, setScenarios] = useState<Pick<ScenarioPublic, "id" | "title" | "tags" | "difficulty">[]>([]);
  const [scenario, setScenario] = useState("rate_limiter");
  const [ai, setAi] = useState(params.get("ai") === "on" ? "unguarded" : "off");
  const [qt, setQt] = useState("repository");
  const [dur, setDur] = useState("60");
  const [trap, setTrap] = useState("realistic");
  const [strict, setStrict] = useState("standard");
  const [hints, setHints] = useState("3");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => { api.get<typeof scenarios>("/api/scenarios").then(setScenarios).catch((e) => setErr(e.message)); }, []);

  async function start() {
    setBusy(true); setErr("");
    const sid = scenario === "surprise" ? scenarios[Math.floor(Math.random() * scenarios.length)]?.id : scenario;
    try {
      const s = await api.post<{ id: string }>("/api/sessions", {
        scenario_id: sid, ai_mode: ai, question_type: qt, duration_min: Number(dur), trap_policy: trap, strictness: strict, hint_budget: Number(hints),
      });
      nav(`/session/${s.id}`);
    } catch (e: any) { setErr(e.message); setBusy(false); }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6 p-8">
      <h1 className="text-2xl font-semibold">Session setup</h1>
      <div className="card space-y-5">
        <Radio label="Scenario" value={scenario} set={setScenario}
          opts={[...scenarios.map((s) => [s.id, `${s.title} (difficulty ${s.difficulty})`] as Opt), ["surprise", "Surprise me"]]} />
        <Radio label="AI assistant" value={ai} set={setAi} opts={[["off", "AI OFF", "No assistant; external AI prohibited"],
          ["guarded", "AI ON: guarded", "Helps with syntax and concepts; no full solutions"], ["unguarded", "AI ON: unguarded", "Use freely; it can be wrong"]]} />
        {ai !== "off" && (
          <Radio label="Planted AI flaws (trap policy)" value={trap} set={setTrap}
            opts={[["off", "Off"], ["realistic", "Realistic (~40%)"], ["adversarial", "Adversarial"]]} />
        )}
        <Radio label="Question type" value={qt} set={setQt} opts={[["repository", "Repository"], ["coding", "Coding (Ask mode only)"]]} />
        <Radio label="Duration" value={dur} set={setDur} opts={[["60", "60 min"], ["30", "30 min quick rep"]]} />
        <Radio label="Interviewer" value={strict} set={setStrict} opts={[["gentle", "Gentle"], ["standard", "Standard"], ["tough", "Tough"]]} />
        <Radio label="Hint budget" value={hints} set={setHints} opts={[["0", "0"], ["3", "3"], ["5", "5"]]} />
      </div>
      {err && <div className="text-danger">{err}</div>}
      <div className="flex items-center gap-3">
        <button className="btn-primary px-5 py-2 text-base" disabled={busy} onClick={start}>{busy ? "Starting..." : "Start session"}</button>
        <span className="text-sm text-muted">The timer starts immediately. Narrate as you go.</span>
      </div>
    </div>
  );
}
