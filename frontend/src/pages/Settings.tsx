import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { applyTheme, getTheme } from "../lib/theme";

type S = { api_key_present: boolean; llm_enabled: boolean; interviewer_model: string; assistant_model: string; grader_model: string;
  fast_model: string; max_session_usd: number; sandbox_timeout_sec: number; onsite_date: string; onsite_label: string };

export default function Settings() {
  const [s, setS] = useState<S | null>(null);
  const [date, setDate] = useState("");
  const [label, setLabel] = useState("");
  const [theme, setTheme] = useState(getTheme());
  const [msg, setMsg] = useState("");
  useEffect(() => { api.get<S>("/api/settings").then((r) => { setS(r); setDate(r.onsite_date); setLabel(r.onsite_label); }); }, []);
  async function save() {
    await api.put("/api/settings", { onsite_date: date, onsite_label: label, theme });
    applyTheme(theme); setMsg("Saved.");
  }
  if (!s) return <div className="p-8 text-muted">Loading...</div>;
  const row = (k: string, v: string) => <div className="flex justify-between border-b border-line py-1.5 text-sm"><span className="text-muted">{k}</span><span className="font-mono">{v}</span></div>;
  return (
    <div className="mx-auto max-w-2xl space-y-6 p-8">
      <h1 className="text-2xl font-semibold">Settings</h1>
      <div className="card">
        <div className="label mb-2">LLM</div>
        {row("API key", s.api_key_present ? "present (from .env)" : "missing: scripted mode")}
        {row("Interviewer model", s.interviewer_model)}
        {row("Assistant model", s.assistant_model)}
        {row("Grader model", s.grader_model)}
        {row("Cost cap per session", `$${s.max_session_usd.toFixed(2)}`)}
        {row("Sandbox timeout", `${s.sandbox_timeout_sec}s`)}
        <p className="mt-2 text-xs text-muted">Change these in <code>.env</code> and restart the backend.</p>
      </div>
      <div className="card space-y-3">
        <div className="label">Countdown</div>
        <input className="input" value={label} onChange={(e) => setLabel(e.target.value)} aria-label="Event label" />
        <input className="input" type="date" value={date} onChange={(e) => setDate(e.target.value)} aria-label="Event date" />
        <div className="label">Theme</div>
        <div className="flex gap-2">
          {(["dark", "light"] as const).map((t) => (
            <button key={t} className={`chip ${theme === t ? "chip-on" : ""}`} onClick={() => { setTheme(t); applyTheme(t); }}>{t === "dark" ? "Navy (dark)" : "Blush (light)"}</button>
          ))}
        </div>
        <button className="btn-primary" onClick={save}>Save</button> <span className="text-sm text-muted">{msg}</span>
      </div>
    </div>
  );
}
