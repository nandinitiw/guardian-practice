import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../lib/api";

type Row = { id: string; scenario_id: string; ai_mode: string; status: string; started_at: number; weighted_total: number | null };
type Trend = { trend: (Record<string, number> & { ts: number; total: number })[] };
const LINES: [string, string][] = [["debugging", "#EE9BAC"], ["verification", "#3DBE8B"], ["security_review", "#F2B84B"], ["communication", "#8FB3FF"], ["comprehension", "#F7C6CF"]];

export default function History() {
  const [rows, setRows] = useState<Row[]>([]);
  const [trend, setTrend] = useState<Trend["trend"]>([]);
  useEffect(() => {
    api.get<Row[]>("/api/sessions").then(setRows);
    api.get<Trend>("/api/stats").then((s) => setTrend(s.trend.map((t, i) => ({ ...t, n: i + 1 }))));
  }, []);
  return (
    <div className="mx-auto max-w-5xl space-y-6 p-8">
      <h1 className="text-2xl font-semibold">History and progress</h1>
      {trend.length > 1 && (
        <div className="card h-72">
          <div className="label mb-2">Competency trend (1-4)</div>
          <ResponsiveContainer width="100%" height="90%">
            <LineChart data={trend}>
              <CartesianGrid stroke="var(--line)" strokeDasharray="3 3" />
              <XAxis dataKey="n" stroke="var(--muted)" fontSize={12} />
              <YAxis domain={[1, 4]} ticks={[1, 2, 3, 4]} stroke="var(--muted)" fontSize={12} />
              <Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--line)" }} />
              <Legend />
              {LINES.map(([k, c]) => <Line isAnimationActive={false} key={k} dataKey={k} stroke={c} strokeWidth={2} dot={{ r: 3 }} />)}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
      <div className="card">
        <table className="w-full text-sm">
          <thead><tr className="label text-left"><th className="py-1">Started</th><th>Scenario</th><th>Mode</th><th>Status</th><th>Score</th><th /></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className="border-t border-line">
                <td className="py-1.5">{new Date(r.started_at * 1000).toLocaleString()}</td>
                <td>{r.scenario_id}</td><td>{r.ai_mode === "off" ? "AI OFF" : `AI ON (${r.ai_mode})`}</td><td>{r.status}</td>
                <td>{r.weighted_total ?? "-"}</td>
                <td>{r.status === "active" ? <Link className="text-accent" to={`/session/${r.id}`}>Resume</Link> : <Link className="text-accent" to={`/report/${r.id}`}>Report</Link>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!rows.length && <p className="text-sm text-muted">No sessions yet.</p>}
      </div>
    </div>
  );
}
