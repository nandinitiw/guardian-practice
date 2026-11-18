import { useState } from "react";

export default function NarrationBox({ onSend, disabled, count }: { onSend: (t: string) => void; disabled: boolean; count: number }) {
  const [t, setT] = useState("");
  return (
    <form className="flex items-center gap-2 border-t border-line bg-panel px-3 py-2"
      onSubmit={(e) => { e.preventDefault(); if (t.trim()) { onSend(t.trim()); setT(""); } }}>
      <span className="label whitespace-nowrap">Think out loud</span>
      <input className="input" value={t} disabled={disabled} onChange={(e) => setT(e.target.value)}
        placeholder="I expect X because Y. Let me confirm by... (Enter to post; the interviewer hears this)" aria-label="Narration" />
      <span className="whitespace-nowrap text-[11px] text-muted">{count} said</span>
    </form>
  );
}
