export function fmtClock(sec: number): string {
  const s = Math.max(0, Math.floor(sec));
  const m = Math.floor(s / 60);
  return `${String(m).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

export function daysUntil(isoDate: string, now: Date = new Date()): number {
  const [y, m, d] = isoDate.split("-").map(Number);
  if (!y || !m || !d) return NaN;
  const target = Date.UTC(y, m - 1, d);
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((target - today) / 86_400_000);
}

export function weekdayLabel(isoDate: string): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  if (!y || !m || !d) return isoDate;
  const dt = new Date(y, m - 1, d);
  return `${dt.toLocaleDateString(undefined, { weekday: "short" })} ${m}/${d}`;
}

export type CodeBlock = { lang: string; code: string };
export function extractCodeBlocks(md: string): CodeBlock[] {
  const out: CodeBlock[] = [];
  const re = /```(\w*)\n([\s\S]*?)```/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(md))) out.push({ lang: m[1] || "", code: m[2] });
  return out;
}

export const approxTokens = (s: string) => Math.ceil(s.length / 4);

export function competencyLabel(k: string): string {
  return k.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

/** Markdown export of a report transcript. */
export function transcriptMarkdown(
  title: string,
  items: { t_min: number; channel: string; role: string; content: string }[],
): string {
  const who = (c: string, r: string) =>
    c === "narration" ? "You (narration)" : r === "user" ? (c === "assistant" ? "You -> AI" : "You") : c === "assistant" ? "AI assistant" : "Interviewer";
  return [`# ${title} transcript`, "", ...items.map((i) => `**[${i.t_min.toFixed(1)}m] ${who(i.channel, i.role)}:** ${i.content}\n`)].join("\n");
}
