import { useEffect, useMemo, useRef, useState } from "react";
import type { Msg, RunResult, SessionState } from "../lib/api";
import PendingToolCall, { type Pending } from "./PendingToolCall";
import { approxTokens } from "../lib/format";
import { postSSE } from "../lib/sse";
import Markdown from "./Markdown";

type Props = {
  s: SessionState;
  files: Record<string, string>;
  activeFile: string;
  getSelection: () => string;
  messages: Msg[];
  onMessages: (m: Msg[]) => void;
  onInsert: (code: string) => void;
  locked: boolean;
  flush: () => Promise<void>;
  onFileUpdated: (path: string, content: string) => void;
  onTestResult: (r: RunResult) => void;
};

const MODE_HELP: Record<string, string> = {
  plan: "Works out an approach first. Returns a Markdown plan, no code changes.",
  ask: "Q&A about the problem, code, or files. Tag context for better answers.",
  agent: "Proposes edits and test runs. You Allow each tool call, then Accept or Reject each hunk.",
};

export default function AssistantPanel({ s, files, activeFile, getSelection, messages, onMessages, onInsert, locked, flush, onFileUpdated, onTestResult }: Props) {
  const [pending, setPending] = useState<Pending[]>([]);
  const modes = s.assistant_modes;
  const [mode, setMode] = useState(modes.includes("ask") ? "ask" : modes[0]);
  const [tags, setTags] = useState<string[]>([]);
  const [text, setText] = useState("");
  const [streaming, setStreaming] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [model, setModel] = useState(s.assistant_models[0] ?? "");
  const [serverTokens, setServerTokens] = useState<number | null>(null);
  const abort = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [messages.length, streaming]);

  const tagOptions = ["@problem-statement", "@tests", "@selection", ...Object.keys(files).filter((f) => !f.endsWith(".md") || f.includes("rules")).map((f) => `@file:${f}`)];
  const toggle = (t: string) => setTags((cur) => (cur.includes(t) ? cur.filter((x) => x !== t) : [...cur, t]));

  const estTokens = useMemo(() => {
    let n = approxTokens(Object.keys(files).join(", "));
    for (const t of tags) {
      if (t === "@problem-statement") n += approxTokens(s.scenario.brief + (files[s.scenario.business_rules_file] ?? ""));
      else if (t === "@tests") n += Object.entries(files).filter(([p]) => p.startsWith("tests/")).reduce((a, [, c]) => a + approxTokens(c), 0);
      else if (t.startsWith("@file:")) n += approxTokens(files[t.slice(6)] ?? "");
    }
    return n;
  }, [tags, files, s.scenario]);

  async function send() {
    if (!text.trim() || busy) return;
    const t = text;
    setBusy(true); setErr(""); setText("");
    onMessages([{ id: -Date.now(), ts: Date.now() / 1000, channel: "assistant", role: "user", content: `${tags.length ? tags.join(" ") + "\n" : ""}${t}` }]);
    const ctrl = new AbortController();
    abort.current = ctrl;
    let acc = "";
    try {
      await postSSE(`/api/sessions/${s.id}/assistant`, {
        mode, text: t, tags, selection: tags.includes("@selection") ? getSelection() : "", open_file: activeFile, model: model || undefined,
      }, (e) => {
        if (e.context) setServerTokens(e.context.tokens);
        if (e.delta !== undefined) { acc += e.delta; setStreaming(acc); }
        if (e.replace !== undefined) { acc = e.replace; setStreaming(acc); }
        if (e.message) { onMessages([e.message]); setStreaming(""); }
        if (e.pending) setPending((cur) => [...cur, e.pending]);
        if (e.error) setErr(e.error);
      }, ctrl.signal);
    } catch (e: any) {
      if (e.name !== "AbortError") setErr(e.message);
      else if (acc) onMessages([{ id: -Date.now(), ts: Date.now() / 1000, channel: "assistant", role: "assistant", content: acc + "\n\n_(stopped)_" }]);
    } finally { setBusy(false); setStreaming(""); abort.current = null; }
  }

  const chat = messages.filter((m) => m.channel === "assistant");
  const tokens = serverTokens ?? estTokens;
  return (
    <div className="flex h-full flex-col">
      <div className="space-y-2 border-b border-line p-2">
        <div className="flex items-center gap-1">
          {["plan", "ask", "agent"].map((m) => (
            <button key={m} disabled={!modes.includes(m)} onClick={() => setMode(m)}
              className={`chip capitalize ${mode === m ? "chip-on" : ""} disabled:opacity-40`}
              title={modes.includes(m) ? MODE_HELP[m] : "Not available in this session (guarded or coding question)"}>{m}</button>
          ))}
          <span className="ml-auto text-[11px] text-muted">{s.ai_mode === "guarded" ? "Guarded" : "Unguarded"}</span>
          {s.assistant_models.length > 0 && (
            <select className="input !w-auto py-0.5 text-xs" value={model} onChange={(e) => setModel(e.target.value)} aria-label="Model">
              {s.assistant_models.map((m) => <option key={m}>{m}</option>)}
            </select>
          )}
        </div>
        <div className="flex flex-wrap gap-1">
          {tagOptions.map((t) => (
            <button key={t} className={`chip ${tags.includes(t) ? "chip-on" : ""}`} onClick={() => toggle(t)}>{t.replace("@file:", "@")}</button>
          ))}
        </div>
        <div className="flex items-center gap-2 text-[11px] text-muted">
          <span>Context</span>
          <div className="h-1.5 flex-1 overflow-hidden rounded bg-bg">
            <div className="h-full bg-accent" style={{ width: `${Math.min(100, (tokens / 4000) * 100)}%` }} />
          </div>
          <span>~{tokens} tokens</span>
        </div>
        {!tags.includes("@problem-statement") && <div className="text-[11px] text-warn">Tip: tag @problem-statement so the assistant has accurate context.</div>}
      </div>
      <div className="scroll-thin min-h-0 flex-1 space-y-2 overflow-auto p-3">
        {chat.length === 0 && <div className="text-xs text-muted">{MODE_HELP[mode]} Review every suggestion before you use it.</div>}
        {chat.map((m) => (
          <div key={m.id} id={`msg-${m.id}`} className={`rounded-xl px-3 py-2 text-sm ${m.role === "user" ? "ml-8 bg-accent-soft text-ink whitespace-pre-wrap" : "bg-panel2"}`}>
            {m.role === "user" ? m.content : <Markdown onInsert={locked ? undefined : onInsert}>{m.content}</Markdown>}
          </div>
        ))}
        {streaming && <div className="rounded-xl bg-panel2 px-3 py-2 text-sm"><Markdown>{streaming}</Markdown></div>}
        {pending.map((p) => (
          <PendingToolCall key={p.id} sid={s.id} p={p} beforeAllow={flush} onFileUpdated={onFileUpdated} onTestResult={onTestResult}
            onDone={(id) => setTimeout(() => setPending((cur) => cur.filter((x) => x.id !== id)), 4000)} />
        ))}
        {err && <div className="text-xs text-warn">{err}</div>}
        <div ref={end} />
      </div>
      <form className="flex gap-2 border-t border-line p-2" onSubmit={(e) => { e.preventDefault(); send(); }}>
        <textarea className="input h-16 resize-none" placeholder={mode === "plan" ? "Describe the goal; the assistant will plan first..." : mode === "agent" ? "Describe the change. You'll approve each edit." : "Ask about the code. Be specific: context, constraints, goal."}
          value={text} disabled={locked} onChange={(e) => setText(e.target.value)} aria-label="Prompt the assistant"
          onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); send(); } }} />
        {busy ? <button type="button" className="btn" onClick={() => abort.current?.abort()}>Stop</button>
          : <button className="btn-primary" disabled={locked}>Send</button>}
      </form>
    </div>
  );
}
