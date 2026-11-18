const TEMPLATE = `## Trace table
| call | now | deque before | evicted | allowed? | deque after |
|------|-----|--------------|---------|----------|-------------|
|      |     |              |         |          |             |

## Timeline
0 ----|----|----|----|----|----|----|----|----|----| 10
   window: [now - window, now)

## Invariant
- After allow() returns: ...
`;

export default function Scratchpad({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <div className="flex h-full flex-col gap-2 p-3">
      <div className="flex items-center justify-between">
        <span className="label">Draw this (the interviewer and grader see this text)</span>
        {!value && <button className="btn-ghost" onClick={() => onChange(TEMPLATE)}>Insert template</button>}
      </div>
      <textarea className="input min-h-0 flex-1 resize-none font-mono text-xs" value={value} onChange={(e) => onChange(e.target.value)}
        placeholder="Sketch the trace: a table of the deque before and after each call, or a timeline." aria-label="Scratchpad" />
    </div>
  );
}
