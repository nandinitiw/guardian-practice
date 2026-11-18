import { useState } from "react";
import type { FileRunResult, RunResult } from "../lib/api";

type Props = {
  result: RunResult | null;
  fileResult: FileRunResult | null;
  running: boolean;
  activePy: string | null;
  onRunTests: () => void;
  onRunFile: () => void;
};

export default function TestPanel(p: Props) {
  const [showOut, setShowOut] = useState(false);
  const r = p.result;
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2 border-b border-line px-3 py-1.5">
        <button className="btn-primary" disabled={p.running} onClick={p.onRunTests} title="Ctrl/Cmd+Enter">
          {p.running ? "Running..." : "Run tests"}
        </button>
        <button className="btn" disabled={p.running || !p.activePy} onClick={p.onRunFile}>Run file{p.activePy ? `: ${p.activePy.split("/").pop()}` : ""}</button>
        {r && (
          <span className="ml-2 text-xs">
            <span className="text-success">{r.passed.length} passed</span>
            {" / "}
            <span className={r.failed.length ? "text-danger" : "text-muted"}>{r.failed.length} failed</span>
            <span className="text-muted"> in {r.duration_sec}s</span>
            {r.collection_error && <span className="ml-2 text-warn">collection error</span>}
            {r.timed_out && <span className="ml-2 text-warn">timed out</span>}
          </span>
        )}
        <span className="ml-auto text-[11px] text-muted">Visible tests only. Hidden tests run on submit.</span>
      </div>
      <div className="scroll-thin min-h-0 flex-1 overflow-auto px-3 py-2 font-mono text-xs">
        {!r && !p.fileResult && <div className="text-muted">Run the tests to see results here.</div>}
        {p.fileResult && (
          <div className="mb-2">
            <div className="label mb-1">Run file (exit {p.fileResult.exit_code})</div>
            <pre className="whitespace-pre-wrap">{p.fileResult.stdout}</pre>
            {p.fileResult.stderr && <pre className="whitespace-pre-wrap text-danger">{p.fileResult.stderr}</pre>}
          </div>
        )}
        {r && (
          <>
            <ul className="space-y-1">
              {r.results.map((t) => (
                <li key={t.classname + t.name}>
                  <span className={t.outcome === "passed" ? "text-success" : "text-danger"}>{t.outcome === "passed" ? "PASS" : "FAIL"}</span>{" "}
                  {t.name}
                  {t.outcome !== "passed" && t.message && (
                    <pre className="mt-1 max-h-40 overflow-auto whitespace-pre-wrap rounded bg-bg p-2 text-[11px] text-muted">{t.message.slice(0, 1500)}</pre>
                  )}
                </li>
              ))}
            </ul>
            <button className="btn-ghost mt-2" onClick={() => setShowOut((v) => !v)}>{showOut ? "Hide" : "Show"} raw output</button>
            {showOut && <pre className="mt-1 whitespace-pre-wrap text-[11px] text-muted">{r.stdout}</pre>}
          </>
        )}
      </div>
    </div>
  );
}
