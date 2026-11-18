import Editor, { DiffEditor, OnMount } from "@monaco-editor/react";
import { useEffect, useState } from "react";
import "../lib/monaco";
import { monacoTheme } from "../lib/theme";

type Props = {
  tabs: string[];
  active: string;
  content: string;
  original: string;
  readonly: boolean;
  dirty: Set<string>;
  diff: boolean;
  onSelectTab: (p: string) => void;
  onCloseTab: (p: string) => void;
  onChange: (v: string) => void;
  onMount: OnMount;
  onRunTests: () => void;
};

const lang = (p: string) => (p.endsWith(".py") ? "python" : p.endsWith(".md") ? "markdown" : p.endsWith(".yaml") || p.endsWith(".yml") ? "yaml" : "plaintext");

export default function EditorPane(p: Props) {
  const [theme, setTheme] = useState(monacoTheme());
  useEffect(() => {
    const h = () => setTheme(monacoTheme());
    window.addEventListener("gp-theme", h);
    return () => window.removeEventListener("gp-theme", h);
  }, []);
  const opts = { fontSize: 13, fontFamily: "JetBrains Mono, ui-monospace, monospace", minimap: { enabled: false },
    scrollBeyondLastLine: false, tabSize: 4, insertSpaces: true, automaticLayout: true, readOnly: p.readonly, renderWhitespace: "selection" as const,
    wordWrap: (p.active.endsWith(".py") ? "off" : "on") as "off" | "on" };
  return (
    <div className="flex h-full flex-col">
      <div className="scroll-thin flex overflow-x-auto border-b border-line bg-panel">
        {p.tabs.map((t) => (
          <div key={t} className={`flex shrink-0 items-center gap-2 whitespace-nowrap border-r border-line px-3 py-1.5 text-xs font-mono ${t === p.active ? "bg-bg text-fg" : "text-muted"}`}>
            <button onClick={() => p.onSelectTab(t)}>{t.split("/").pop()}{p.dirty.has(t) && <span className="text-accent"> *</span>}</button>
            <button className="opacity-50 hover:opacity-100" aria-label={`Close ${t}`} onClick={() => p.onCloseTab(t)}>x</button>
          </div>
        ))}
      </div>
      <div className="min-h-0 flex-1">
        {!p.active ? (
          <div className="flex h-full items-center justify-center text-sm text-muted">Open a file from the tree.</div>
        ) : p.diff ? (
          <DiffEditor key={`diff-${p.active}`} original={p.original} modified={p.content} language={lang(p.active)} theme={theme}
            options={{ ...opts, readOnly: true, renderSideBySide: true }} />
        ) : (
          <Editor key={p.active} path={p.active} value={p.content} language={lang(p.active)} theme={theme} options={opts}
            onChange={(v) => p.onChange(v ?? "")}
            onMount={(ed, m) => {
              ed.addCommand(m.KeyMod.CtrlCmd | m.KeyCode.Enter, () => p.onRunTests());
              p.onMount(ed, m);
            }} />
        )}
      </div>
    </div>
  );
}
