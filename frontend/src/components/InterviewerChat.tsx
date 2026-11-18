import { useEffect, useRef, useState } from "react";
import type { Msg } from "../lib/api";
import { postSSE } from "../lib/sse";
import Markdown from "./Markdown";

type Props = {
  sid: string;
  messages: Msg[];
  onMessages: (m: Msg[]) => void;
  hintsLeft: number;
  onHint: () => void;
  locked: boolean;
};

export default function InterviewerChat({ sid, messages, onMessages, hintsLeft, onHint, locked }: Props) {
  const [text, setText] = useState("");
  const [streaming, setStreaming] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [lastText, setLastText] = useState("");
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [messages.length, streaming]);

  async function send(t: string) {
    if (!t.trim() || busy) return;
    setBusy(true); setErr(""); setLastText(t); setText("");
    const local: Msg[] = [{ id: -Date.now(), ts: Date.now() / 1000, channel: "interviewer", role: "user", content: t }];
    onMessages(local);
    let acc = "";
    try {
      await postSSE(`/api/sessions/${sid}/chat`, { text: t }, (e) => {
        if (e.delta !== undefined) { acc += e.delta; setStreaming(acc); }
        if (e.message) { onMessages([e.message]); acc = ""; setStreaming(""); }
        if (e.error) setErr(e.error);
      });
    } catch (e: any) {
      setErr(`Couldn't reach the interviewer: ${e.message}`);
    } finally { setBusy(false); setStreaming(""); }
  }

  const chat = messages.filter((m) => m.channel === "interviewer" || m.channel === "narration");
  return (
    <div className="flex h-full flex-col">
      <div className="scroll-thin min-h-0 flex-1 space-y-2 overflow-auto p-3">
        {chat.map((m) => (
          <div key={m.id} id={`msg-${m.id}`} className={`flex ${m.role === "user" ? "justify-end" : ""}`}>
            <div className={`max-w-[88%] rounded-xl px-3 py-2 text-sm ${m.channel === "narration" ? "border border-dashed border-line text-muted italic" : m.role === "user" ? "bg-accent-soft text-ink" : "bg-panel2"}`}>
              {m.channel === "narration" && <span className="label mr-1 not-italic">thinking aloud</span>}
              {m.role === "user" ? m.content : <Markdown>{m.content}</Markdown>}
            </div>
          </div>
        ))}
        {streaming && <div className="max-w-[88%] rounded-xl bg-panel2 px-3 py-2 text-sm">{streaming}</div>}
        {err && (
          <div className="flex items-center gap-2 text-xs text-warn">{err}
            {lastText && <button className="btn-ghost" onClick={() => send(lastText)}>retry</button>}
          </div>
        )}
        <div ref={end} />
      </div>
      <form className="flex gap-2 border-t border-line p-2" onSubmit={(e) => { e.preventDefault(); send(text); }}>
        <input className="input" placeholder={locked ? "Session submitted" : "Ask a clarifying question or answer..."} value={text}
          disabled={locked} onChange={(e) => setText(e.target.value)} aria-label="Message the interviewer" />
        <button className="btn-primary" disabled={busy || locked}>Send</button>
        <button type="button" className="btn" disabled={locked || hintsLeft <= 0} onClick={onHint} title="Counts against your hint budget">
          Raise hand ({hintsLeft})
        </button>
      </form>
    </div>
  );
}
