import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { competencyLabel, fmtClock } from "../lib/format";
import Markdown from "../components/Markdown";

type Q = { id: string; theme: string; text: string; suggested_stories: { id: number; title: string }[] };
type Story = { id?: number; title: string; themes: string[]; situation: string; action: string; result: string; reflection: string };
type FB = { scores: Record<string, number>; strengths: string[]; improvements: string[]; overclaim_flags: string[]; tighter_version: string; stats?: { words: number }; source: string };
const BLANK: Story = { title: "", themes: [], situation: "", action: "", result: "", reflection: "" };

export default function Behavioral() {
  const [themes, setThemes] = useState<string[]>([]);
  const [theme, setTheme] = useState("");
  const [q, setQ] = useState<Q | null>(null);
  const [answer, setAnswer] = useState("");
  const [fb, setFb] = useState<FB | null>(null);
  const [start, setStart] = useState(Date.now());
  const [now, setNow] = useState(Date.now());
  const [stories, setStories] = useState<Story[]>([]);
  const [edit, setEdit] = useState<Story | null>(null);
  const [listening, setListening] = useState(false);
  const rec = useRef<any>(null);

  const next = async (t = theme) => {
    setFb(null); setAnswer(""); setStart(Date.now());
    setQ(await api.get<Q>(`/api/behavioral/question${t ? `?theme=${t}` : ""}`));
  };
  const loadStories = async () => setStories(await api.get<Story[]>("/api/stories"));
  useEffect(() => {
    api.get<{ themes: string[] }>("/api/behavioral/questions").then((r) => setThemes(r.themes));
    next(); loadStories();
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function submit() {
    if (!q || !answer.trim()) return;
    setFb(await api.post<FB>("/api/behavioral/attempt", { question_id: q.id, answer }));
  }
  async function saveStory() {
    if (!edit || !edit.title.trim()) return;
    if (edit.id) await api.put(`/api/stories/${edit.id}`, edit); else await api.post("/api/stories", edit);
    setEdit(null); loadStories();
  }
  function toggleMic() {
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) { alert("Speech recognition isn't available in this browser. Try Chrome."); return; }
    if (listening) { rec.current?.stop(); setListening(false); return; }
    const r = new SR(); r.continuous = true; r.interimResults = false;
    r.onresult = (e: any) => { let t = ""; for (let i = e.resultIndex; i < e.results.length; i++) t += e.results[i][0].transcript; setAnswer((a) => (a ? a + " " : "") + t.trim()); };
    r.onend = () => setListening(false);
    rec.current = r; r.start(); setListening(true);
  }
  const left = 120 - (now - start) / 1000;

  return (
    <div className="scroll-thin h-full overflow-auto">
      <div className="mx-auto grid max-w-6xl gap-6 p-8 lg:grid-cols-[1fr_340px]">
        <div className="space-y-4">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold">Behavioral practice</h1>
            <select className="input ml-auto !w-auto" value={theme} onChange={(e) => { setTheme(e.target.value); next(e.target.value); }} aria-label="Theme">
              <option value="">Any theme</option>
              {themes.map((t) => <option key={t} value={t}>{t.replace(/_/g, " ")}</option>)}
            </select>
            <button className="btn" onClick={() => next()}>New question</button>
          </div>
          {q && (
            <div className="card space-y-3">
              <div className="flex items-center justify-between"><span className="label">{q.theme.replace(/_/g, " ")}</span>
                {!fb && <span className={`font-mono ${left < 20 ? "text-danger" : ""}`}>{left > 0 ? fmtClock(left) : "2:00 is up"}</span>}</div>
              <div className="text-lg font-medium">{q.text}</div>
              {q.suggested_stories.length > 0 && <div className="text-xs text-muted">Stories that fit: {q.suggested_stories.map((s) => s.title).join(", ")}</div>}
              <textarea className="input h-48" value={answer} onChange={(e) => setAnswer(e.target.value)} placeholder="Situation, task, action (what YOU did), result (one number), what you'd do differently." aria-label="Your answer" />
              <div className="flex items-center gap-2">
                <button className="btn-primary" onClick={submit}>Get feedback</button>
                <button className="btn" onClick={toggleMic}>{listening ? "Stop mic" : "Speak (mic)"}</button>
                <span className="text-xs text-muted">{answer.split(/\s+/).filter(Boolean).length} words</span>
              </div>
            </div>
          )}
          {fb && (
            <div className="card space-y-3">
              <div className="flex flex-wrap gap-3 text-sm">
                {Object.entries(fb.scores).map(([k, v]) => <span key={k} className="chip">{competencyLabel(k)}: <span className="ml-1 text-fg">{v}/4</span></span>)}
                <span className="text-xs text-muted">{fb.source === "llm" ? "LLM feedback" : "offline feedback"}</span>
              </div>
              {fb.overclaim_flags.length > 0 && (
                <div className="rounded-lg border border-warn/50 p-2 text-sm"><div className="label mb-1 text-warn">Check for overclaiming</div>
                  <ul className="list-disc pl-5">{fb.overclaim_flags.map((f, i) => <li key={i}>{f}</li>)}</ul></div>
              )}
              {fb.strengths.length > 0 && <div><div className="label text-success">Strengths</div><Markdown>{fb.strengths.map((s) => `- ${s}`).join("\n")}</Markdown></div>}
              {fb.improvements.length > 0 && <div><div className="label text-warn">Improve</div><Markdown>{fb.improvements.map((s) => `- ${s}`).join("\n")}</Markdown></div>}
              {fb.tighter_version && <div><div className="label">Tighter 30-second version (your facts only)</div><p className="text-sm">{fb.tighter_version}</p></div>}
            </div>
          )}
        </div>
        <aside className="card h-fit space-y-3">
          <div className="flex items-center justify-between"><span className="label">Story bank</span><button className="btn-ghost" onClick={() => setEdit({ ...BLANK })}>+ New story</button></div>
          <p className="text-xs text-muted">Your own stories only. Ideas: Pamastay (small team, so credit them), CMU Business Technology Group, Orientation Counselor.</p>
          {edit && (
            <div className="space-y-1.5 rounded-lg border border-line p-2">
              <input className="input" placeholder="Title" value={edit.title} onChange={(e) => setEdit({ ...edit, title: e.target.value })} aria-label="Story title" />
              <div className="flex flex-wrap gap-1">
                {themes.map((t) => <button key={t} className={`chip ${edit.themes.includes(t) ? "chip-on" : ""}`}
                  onClick={() => setEdit({ ...edit, themes: edit.themes.includes(t) ? edit.themes.filter((x) => x !== t) : [...edit.themes, t] })}>{t.replace(/_/g, " ")}</button>)}
              </div>
              {(["situation", "action", "result", "reflection"] as const).map((k) => (
                <textarea key={k} className="input h-14 text-xs" placeholder={k === "result" ? "Result (one concrete number or outcome)" : k === "reflection" ? "What you'd do differently" : k[0].toUpperCase() + k.slice(1)}
                  value={edit[k]} onChange={(e) => setEdit({ ...edit, [k]: e.target.value })} aria-label={k} />
              ))}
              <div className="flex gap-2"><button className="btn-primary" onClick={saveStory}>Save</button><button className="btn" onClick={() => setEdit(null)}>Cancel</button></div>
            </div>
          )}
          <ul className="space-y-1 text-sm">
            {stories.map((s) => (
              <li key={s.id} className="flex items-center justify-between">
                <button className="truncate text-left hover:text-accent" onClick={() => setEdit(s)}>{s.title}</button>
                <button className="btn-ghost" onClick={async () => { if (confirm("Delete this story?")) { await api.del(`/api/stories/${s.id}`); loadStories(); } }}>del</button>
              </li>
            ))}
          </ul>
        </aside>
      </div>
    </div>
  );
}
