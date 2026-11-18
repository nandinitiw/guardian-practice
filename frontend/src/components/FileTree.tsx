import { useState } from "react";

type Props = {
  paths: string[];
  readonly: Set<string>;
  dirty: Set<string>;
  active: string;
  onOpen: (p: string) => void;
  onCreate: (p: string) => void;
  onRename: (from: string, to: string) => void;
  onDelete: (p: string) => void;
  locked: boolean;
};

export default function FileTree(p: Props) {
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const sorted = [...p.paths].sort((a, b) => {
    const da = a.includes("/"), db = b.includes("/");
    return da === db ? a.localeCompare(b) : da ? 1 : -1;
  });
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between px-3 py-2">
        <span className="label">Files</span>
        {!p.locked && <button className="btn-ghost" onClick={() => setCreating(true)} aria-label="New file">+ New</button>}
      </div>
      {creating && (
        <form className="px-2 pb-2" onSubmit={(e) => { e.preventDefault(); if (name.trim()) p.onCreate(name.trim()); setName(""); setCreating(false); }}>
          <input autoFocus className="input text-xs" placeholder="tests/test_edge.py" value={name}
            onChange={(e) => setName(e.target.value)} onBlur={() => setCreating(false)} />
        </form>
      )}
      <ul className="scroll-thin flex-1 overflow-auto pb-2 text-sm">
        {sorted.map((path) => {
          const depth = path.split("/").length - 1;
          const base = path.split("/").pop();
          const dir = path.split("/").slice(0, -1).join("/");
          return (
            <li key={path} className="group">
              <div className={`flex cursor-pointer items-center justify-between px-3 py-1 ${p.active === path ? "bg-panel2 text-fg" : "text-muted hover:text-fg"}`}
                style={{ paddingLeft: 12 + depth * 10 }} onClick={() => p.onOpen(path)}
                role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && p.onOpen(path)}>
                <span className="truncate font-mono text-xs">
                  {dir && <span className="opacity-60">{dir}/</span>}{base}
                  {p.dirty.has(path) && <span className="ml-1 text-accent" title="unsaved">*</span>}
                </span>
                <span className="flex items-center gap-1">
                  {p.readonly.has(path) ? <span className="text-[10px] uppercase opacity-60">read-only</span> : !p.locked && (
                    <span className="hidden gap-1 group-hover:flex">
                      <button className="btn-ghost px-1" title="Rename" onClick={(e) => { e.stopPropagation(); const n = prompt("Rename to", path); if (n && n !== path) p.onRename(path, n); }}>ren</button>
                      <button className="btn-ghost px-1" title="Delete" onClick={(e) => { e.stopPropagation(); if (confirm(`Delete ${path}?`)) p.onDelete(path); }}>del</button>
                    </span>
                  )}
                </span>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
