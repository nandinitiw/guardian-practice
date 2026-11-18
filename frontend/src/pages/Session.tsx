import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import type * as Monaco from "monaco-editor";
import { api, logEvent, type FileRunResult, type Msg, type RunResult, type SessionState } from "../lib/api";
import { fmtClock } from "../lib/format";
import FileTree from "../components/FileTree";
import EditorPane from "../components/EditorPane";
import TestPanel from "../components/TestPanel";
import InterviewerChat from "../components/InterviewerChat";
import AssistantPanel from "../components/AssistantPanel";
import ProblemStatement from "../components/ProblemStatement";
import Scratchpad from "../components/Scratchpad";
import ReviewPanel from "../components/ReviewPanel";
import NarrationBox from "../components/NarrationBox";

type Tab = "interviewer" | "assistant" | "problem" | "scratch" | "review";

export default function SessionPage() {
  const { id = "" } = useParams();
  const nav = useNavigate();
  const [s, setS] = useState<SessionState | null>(null);
  const [err, setErr] = useState("");
  const [files, setFiles] = useState<Record<string, string>>({});
  const [readonly, setReadonly] = useState<Set<string>>(new Set());
  const [dirty, setDirty] = useState<Set<string>>(new Set());
  const [tabs, setTabs] = useState<string[]>([]);
  const [active, setActive] = useState("");
  const [diff, setDiff] = useState(false);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [tab, setTab] = useState<Tab>("interviewer");
  const [run, setRun] = useState<RunResult | null>(null);
  const [fileRun, setFileRun] = useState<FileRunResult | null>(null);
  const [running, setRunning] = useState(false);
  const [now, setNow] = useState(Date.now() / 1000);
  const [offset, setOffset] = useState(0);
  const [savedAt, setSavedAt] = useState<number | null>(null);
  const [saveErr, setSaveErr] = useState("");
  const [scratch, setScratch] = useState("");
  const [notes, setNotes] = useState("");
  const [showNotes, setShowNotes] = useState(false);
  const [interrupt, setInterrupt] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const editorRef = useRef<Monaco.editor.IStandaloneCodeEditor | null>(null);
  const filesRef = useRef(files); filesRef.current = files;
  const dirtyRef = useRef(dirty); dirtyRef.current = dirty;
  const padsRef = useRef({ scratch, notes, sentScratch: "", sentNotes: "" });
  padsRef.current.scratch = scratch; padsRef.current.notes = notes;

  const mergeMessages = useCallback((incoming: Msg[]) => {
    setMessages((cur) => {
      const ids = new Set(cur.map((m) => m.id));
      let next = [...cur];
      for (const m of incoming) {
        if (m.id > 0) next = next.filter((x) => !(x.id < 0 && x.role === m.role && x.content === m.content));
        if (!ids.has(m.id)) next.push(m);
      }
      return next;
    });
  }, []);

  useEffect(() => {
    api.get<SessionState>(`/api/sessions/${id}`).then((st) => {
      setS(st);
      setOffset(st.server_time - Date.now() / 1000);
      const fm: Record<string, string> = {};
      st.files.forEach((f) => (fm[f.path] = f.content));
      setFiles(fm);
      setReadonly(new Set(st.files.filter((f) => f.readonly).map((f) => f.path)));
      const first = (st.scenario.entry_file && fm[st.scenario.entry_file] !== undefined ? st.scenario.entry_file : null) ?? st.files.find((f) => f.path.endsWith(".py") && !f.path.startsWith("tests/"))?.path ?? st.files[0]?.path ?? "";
      setTabs(["README.md", first].filter((p) => fm[p] !== undefined));
      setActive(first);
      setMessages(st.messages);
      setScratch(st.scratchpad); setNotes(st.notes);
      padsRef.current.sentScratch = st.scratchpad; padsRef.current.sentNotes = st.notes;
      if (st.status !== "active") nav(`/report/${id}`);
    }).catch((e) => setErr(e.message));
  }, [id, nav]);

  const locked = !s || s.status !== "active";

  const flush = useCallback(async () => {
    const d = [...dirtyRef.current];
    for (const p of d) {
      try {
        await api.post(`/api/sessions/${id}/files`, { path: p, content: filesRef.current[p] });
        setDirty((cur) => { const n = new Set(cur); if (filesRef.current[p] !== undefined) n.delete(p); return n; });
        setSavedAt(Date.now()); setSaveErr("");
      } catch (e: any) { setSaveErr(e.message); }
    }
    const pr = padsRef.current;
    if (pr.scratch !== pr.sentScratch || pr.notes !== pr.sentNotes) {
      await api.post(`/api/sessions/${id}/pads`, { scratchpad: pr.scratch, notes: pr.notes }).catch(() => undefined);
      pr.sentScratch = pr.scratch; pr.sentNotes = pr.notes;
    }
  }, [id]);

  // autosave every 5 s
  useEffect(() => { const t = setInterval(() => { if (!locked) flush(); }, 5000); return () => clearInterval(t); }, [flush, locked]);
  // clock
  useEffect(() => { const t = setInterval(() => setNow(Date.now() / 1000), 1000); return () => clearInterval(t); }, []);
  // warn on navigation with unsaved edits
  useEffect(() => {
    const h = (e: BeforeUnloadEvent) => { if (dirtyRef.current.size && !locked) { e.preventDefault(); e.returnValue = ""; } };
    window.addEventListener("beforeunload", h);
    return () => window.removeEventListener("beforeunload", h);
  }, [locked]);

  const submit = useCallback(async () => {
    if (submitting) return;
    setSubmitting(true);
    await flush();
    await api.post(`/api/sessions/${id}/submit`).catch(() => undefined);
    nav(`/report/${id}`);
  }, [flush, id, nav, submitting]);

  const remaining = s ? s.duration_min * 60 - (now + offset - s.started_at) : 0;

  // interviewer tick every 10 s
  useEffect(() => {
    if (!s || locked) return;
    const doTick = async () => {
      try {
        const r = await api.post<{ messages: Msg[]; phase: string; phase_index: number; review_unlocked: boolean }>(`/api/sessions/${id}/tick`);
        if (r.messages.length) mergeMessages(r.messages);
        setS((cur) => {
          if (!cur) return cur;
          if (r.review_unlocked && !cur.review_unlocked) { setInterrupt(true); setTab("review"); }
          return { ...cur, phase: r.phase, phase_index: r.phase_index, review_unlocked: r.review_unlocked };
        });
      } catch { /* offline; try again next tick */ }
    };
    doTick();
    const t = setInterval(doTick, 10000);
    return () => clearInterval(t);
  }, [s?.id, locked, id, mergeMessages]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { if (s && !locked && remaining <= 0) submit(); }, [remaining <= 0]); // eslint-disable-line react-hooks/exhaustive-deps

  async function runTests() {
    setRunning(true); setFileRun(null);
    await flush();
    try { setRun(await api.post<RunResult>(`/api/sessions/${id}/run`, { kind: "tests" })); }
    catch (e: any) { setErr(e.message); }
    setRunning(false);
  }
  async function runFile() {
    if (!active.endsWith(".py")) return;
    setRunning(true);
    await flush();
    try { setFileRun(await api.post<FileRunResult>(`/api/sessions/${id}/run`, { kind: "file", path: active })); }
    catch (e: any) { setErr(e.message); }
    setRunning(false);
  }

  function open(p: string) {
    setTabs((t) => (t.includes(p) ? t : [...t, p]));
    setActive(p);
    logEvent(id, "file_opened", { path: p });
  }
  function closeTab(p: string) {
    setTabs((t) => {
      const n = t.filter((x) => x !== p);
      if (active === p) setActive(n[n.length - 1] ?? "");
      return n;
    });
  }
  function edit(v: string) {
    if (!active || readonly.has(active) || locked) return;
    setFiles((f) => ({ ...f, [active]: v }));
    setDirty((d) => new Set(d).add(active));
  }
  async function createFile(p: string) {
    const mod = (s?.scenario.entry_file ?? "").replace(/\.py$/, "");
    const content = p.startsWith("tests/") && p.endsWith(".py") ? `${mod ? `import ${mod}\n` : ""}\n\ndef test_():\n    pass\n` : "";
    try {
      await api.post(`/api/sessions/${id}/files`, { path: p, content });
      setFiles((f) => ({ ...f, [p]: content })); open(p);
    } catch (e: any) { setSaveErr(e.message); }
  }
  async function renameFile(from: string, to: string) {
    await flush();
    try {
      await api.post(`/api/sessions/${id}/files/rename`, { path: from, new_path: to });
      setFiles((f) => { const n = { ...f, [to]: f[from] }; delete n[from]; return n; });
      setTabs((t) => t.map((x) => (x === from ? to : x)));
      if (active === from) setActive(to);
    } catch (e: any) { setSaveErr(e.message); }
  }
  async function deleteFile(p: string) {
    try {
      await api.del(`/api/sessions/${id}/files?path=${encodeURIComponent(p)}`);
      setFiles((f) => { const n = { ...f }; delete n[p]; return n; });
      setDirty((d) => { const n = new Set(d); n.delete(p); return n; });
      closeTab(p);
    } catch (e: any) { setSaveErr(e.message); }
  }
  function insertSnippet(code: string) {
    const ed = editorRef.current;
    if (!ed || !active || readonly.has(active) || diff) { setSaveErr("Open an editable file (not in diff view) to insert."); return; }
    const sel = ed.getSelection();
    if (!sel) return;
    ed.executeEdits("ai-insert", [{ range: sel, text: code, forceMoveMarkers: true }]);
    ed.focus();
    logEvent(id, "ai_snippet_inserted", { text: code, path: active });
  }
  async function hint() {
    const r = await api.post<{ message: Msg; hints_used: number }>(`/api/sessions/${id}/hint`);
    mergeMessages([r.message]);
    setS((cur) => (cur ? { ...cur, hints_used: r.hints_used } : cur));
    setTab("interviewer");
  }
  async function narrate(t: string) {
    mergeMessages([{ id: -Date.now(), ts: Date.now() / 1000, channel: "narration", role: "user", content: t }]);
    const r = await api.post<{ reply: Msg | null }>(`/api/sessions/${id}/narrate`, { text: t });
    // replace optimistic narration with persisted one on next state load; append reply now
    if (r.reply) mergeMessages([r.reply]);
  }
  async function startReviewEarly() {
    const r = await api.post<{ messages: Msg[]; review_unlocked: boolean }>(`/api/sessions/${id}/review/start`);
    mergeMessages(r.messages);
    setS((cur) => (cur ? { ...cur, review_unlocked: r.review_unlocked } : cur));
    setInterrupt(true);
  }

  const narrCount = useMemo(() => messages.filter((m) => m.channel === "narration").length, [messages]);
  if (err && !s) return <div className="p-8 text-danger">{err}</div>;
  if (!s) return <div className="p-8 text-muted">Loading session...</div>;

  const phaseTitle = s.phase === "warmup" ? "Warm-up" : s.phases.find((p) => p.id === s.phase)?.title ?? s.phase;
  const tabsList: [Tab, string][] = [["interviewer", "Interviewer"], ...(s.ai_mode !== "off" ? [["assistant", "AI Assistant"] as [Tab, string]] : []),
    ["problem", "Problem"], ["scratch", "Scratchpad"], ["review", s.review_unlocked ? "Review" : "Review (later)"]];
  const lowTime = remaining < 300;

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-center gap-4 border-b border-line bg-panel px-4 py-2 text-sm">
        <span className={`font-mono text-lg tabular-nums ${lowTime ? "text-danger" : "text-fg"}`} aria-label="Time remaining">{fmtClock(remaining)}</span>
        <span className="chip">Phase: <span className="ml-1 text-fg">{phaseTitle}</span></span>
        <span className="text-muted">Scenario: <span className="text-fg">{s.scenario.title}</span></span>
        <span className="chip">{s.ai_mode === "off" ? "AI OFF" : `AI ON (${s.ai_mode})`}</span>
        {!s.llm_enabled && <span className="chip" title="No API key or cost cap reached: scripted interviewer and assistant">offline mode</span>}
        <span className="ml-auto text-xs text-muted">
          {saveErr ? <span className="text-warn">{saveErr}</span> : dirty.size ? "unsaved changes" : savedAt ? "saved" : ""}
        </span>
        <button className={`btn ${diff ? "border-accent" : ""}`} onClick={() => { setDiff((d) => !d); if (!diff) logEvent(id, "diff_viewed", {}); }}>{diff ? "Exit diff" : "Diff vs start"}</button>
        <button className="btn" onClick={() => setShowNotes((v) => !v)}>Notes</button>
        <button className="btn-primary" disabled={submitting} onClick={() => { if (confirm("Submit for review? Hidden tests will run and the session locks.")) submit(); }}>
          {submitting ? "Submitting..." : "Submit for review"}
        </button>
      </header>
      {s.ai_mode === "off" && <div className="bg-panel2 px-4 py-1 text-center text-xs text-muted">External AI is prohibited in this session.</div>}
      {interrupt && (
        <div className="flex items-center gap-3 border-b border-warn/50 bg-warn/10 px-4 py-2 text-sm">
          <strong className="text-warn">Interviewer:</strong> pause your implementation and review the AI-suggested change in the Review tab.
          <button className="btn-ghost ml-auto" onClick={() => setInterrupt(false)}>Dismiss</button>
        </div>
      )}
      <div className="flex min-h-0 flex-1">
        <aside className="w-56 shrink-0 border-r border-line bg-panel">
          <FileTree paths={Object.keys(files)} readonly={readonly} dirty={dirty} active={active} locked={locked}
            onOpen={open} onCreate={createFile} onRename={renameFile} onDelete={deleteFile} />
        </aside>
        <section className="flex min-w-0 flex-1 flex-col">
          <div className="min-h-0 flex-[3]">
            <EditorPane tabs={tabs} active={active} content={files[active] ?? ""} original={s.start_files[active] ?? ""}
              readonly={readonly.has(active) || locked} dirty={dirty} diff={diff} onSelectTab={setActive} onCloseTab={closeTab}
              onChange={edit} onMount={(ed) => { editorRef.current = ed; }} onRunTests={runTests} />
          </div>
          <div className="min-h-0 flex-[1.3] border-t border-line bg-panel">
            <TestPanel result={run} fileResult={fileRun} running={running} activePy={active.endsWith(".py") ? active : null}
              onRunTests={runTests} onRunFile={runFile} />
          </div>
        </section>
        <aside className="flex w-[400px] shrink-0 flex-col border-l border-line bg-panel">
          <div className="flex border-b border-line" role="tablist">
            {tabsList.map(([k, label]) => (
              <button key={k} role="tab" aria-selected={tab === k} className={`tab ${tab === k ? "tab-active" : ""}`} onClick={() => setTab(k)}>{label}</button>
            ))}
          </div>
          <div className="min-h-0 flex-1">
            <div className={tab === "interviewer" ? "h-full" : "hidden"}>
              <InterviewerChat sid={id} messages={messages} onMessages={mergeMessages} hintsLeft={s.hint_budget - s.hints_used} onHint={hint} locked={locked} />
            </div>
            {s.ai_mode !== "off" && (
              <div className={tab === "assistant" ? "h-full" : "hidden"}>
                <AssistantPanel s={s} files={files} activeFile={active} messages={messages} onMessages={mergeMessages} onInsert={insertSnippet} locked={locked}
                  flush={flush} onTestResult={(r) => { setRun(r); setFileRun(null); }}
                  onFileUpdated={(path, content) => {
                    setFiles((f) => ({ ...f, [path]: content }));
                    setDirty((d) => { const n = new Set(d); n.delete(path); return n; });
                    setTabs((t) => (t.includes(path) ? t : [...t, path])); setActive(path);
                  }}
                  getSelection={() => { const ed = editorRef.current; const sel = ed?.getSelection(); return sel && ed ? ed.getModel()?.getValueInRange(sel) ?? "" : ""; }} />
              </div>
            )}
            {tab === "problem" && <ProblemStatement s={s} rules={files[s.scenario.business_rules_file] ?? ""} />}
            {tab === "scratch" && <Scratchpad value={scratch} onChange={setScratch} />}
            <div className={tab === "review" ? "h-full" : "hidden"}>
              <ReviewPanel sid={id} unlocked={s.review_unlocked} locked={locked} onStartEarly={startReviewEarly} />
            </div>
          </div>
        </aside>
      </div>
      <NarrationBox onSend={narrate} disabled={locked} count={narrCount} />
      {showNotes && (
        <div className="fixed bottom-16 right-[420px] z-20 w-80 rounded-xl border border-line bg-panel p-3 shadow-2xl">
          <div className="mb-1 flex items-center justify-between"><span className="label">Private notes (not graded)</span>
            <button className="btn-ghost" onClick={() => setShowNotes(false)}>close</button></div>
          <textarea className="input h-48 font-mono text-xs" value={notes} onChange={(e) => setNotes(e.target.value)} aria-label="Private notes" />
        </div>
      )}
    </div>
  );
}
