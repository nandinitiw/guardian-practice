type Item = { id: number; t_min: number; type: string; label: string; message_id?: number | null };
const COLOR: Record<string, string> = {
  tests_run: "var(--success)", file_edited: "var(--blush-300)", ai_prompt: "#8FB3FF", trap_delivered: "var(--warn)",
  narration: "var(--muted)", chat_user: "var(--fg)", hint_given: "var(--danger)", review_submitted: "var(--warn)",
  ai_snippet_inserted: "#8FB3FF", submit_for_review: "var(--accent)", review_interrupt: "var(--warn)",
};
const ROWS = ["phase_changed", "chat_user", "narration", "file_edited", "tests_run", "ai_prompt", "trap_delivered", "hint_given"];

export default function Timeline({ items, duration, onPick }: { items: Item[]; duration: number; onPick: (it: Item) => void }) {
  const W = 1000, rowH = 18, H = ROWS.length * rowH + 24;
  const x = (t: number) => 90 + (Math.min(t, duration) / duration) * (W - 100);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Session timeline">
      {ROWS.map((r, i) => (
        <g key={r}>
          <text x={0} y={i * rowH + 13} fontSize={10} fill="var(--muted)">{r.replace(/_/g, " ")}</text>
          <line x1={90} x2={W - 10} y1={i * rowH + 9} y2={i * rowH + 9} stroke="var(--line)" />
        </g>
      ))}
      {Array.from({ length: Math.floor(duration / 10) + 1 }, (_, i) => i * 10).map((m) => (
        <text key={m} x={x(m)} y={H - 4} fontSize={9} fill="var(--muted)" textAnchor="middle">{m}m</text>
      ))}
      {items.map((it) => {
        const row = ROWS.indexOf(it.type === "ai_snippet_inserted" ? "ai_prompt" : it.type === "review_submitted" || it.type === "review_interrupt" || it.type === "submit_for_review" ? "phase_changed" : it.type);
        if (row < 0) return null;
        return (
          <g key={it.id} className="cursor-pointer" onClick={() => onPick(it)}>
            <title>{`${it.t_min.toFixed(1)}m · ${it.label}`}</title>
            {it.type === "phase_changed" ? (
              <line x1={x(it.t_min)} x2={x(it.t_min)} y1={0} y2={H - 14} stroke="var(--accent)" strokeDasharray="3 3" />
            ) : (
              <circle cx={x(it.t_min)} cy={row * rowH + 9} r={it.type === "trap_delivered" ? 5 : 3.5} fill={COLOR[it.type] ?? "var(--fg)"} />
            )}
          </g>
        );
      })}
    </svg>
  );
}
