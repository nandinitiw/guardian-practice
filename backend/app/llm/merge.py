"""Turn an assistant code snippet into a full-file proposal, and split edits into hunks.

The scripted agent answers with snippets (a method or two). `merge_snippet` replaces same-named
functions/classes in the target file, or appends new ones (into the first class when the snippet was
indented, i.e. methods), and adds missing imports at the top.
"""
from __future__ import annotations

import ast
import difflib
import re
import textwrap


def first_python_block(md: str) -> str | None:
    m = re.search(r"```(?:python|py)?\n(.*?)```", md, re.S)
    return m.group(1) if m else None


def _span(node: ast.AST) -> tuple[int, int]:
    start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
    return start, node.end_lineno  # 1-based inclusive


def _indent(code: str, n: int) -> str:
    return textwrap.indent(code, " " * n, lambda line: line.strip() != "")


def merge_snippet(target_src: str, snippet: str) -> str | None:
    raw = snippet.rstrip("\n") + "\n"
    as_methods = bool(re.match(r"^[ \t]+(def|async def|@)", raw))
    code = textwrap.dedent(raw)
    try:
        snip = ast.parse(code)
        tree = ast.parse(target_src)
    except SyntaxError:
        return None
    s_lines = code.splitlines()
    lines = target_src.splitlines()
    imports = [ast.get_source_segment(code, n) for n in snip.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    defs = [n for n in snip.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    if not defs:
        return None
    cls = next((n for n in tree.body if isinstance(n, ast.ClassDef)), None) if as_methods else None
    scope = cls.body if cls else tree.body
    indent = (cls.body[0].col_offset if cls and cls.body else 4) if cls else 0

    edits: list[tuple[int, int, list[str]]] = []  # (start0, end0_exclusive, new lines)
    appends: list[str] = []
    for d in defs:
        a, b = _span(d)
        seg = "\n".join(s_lines[a - 1:b])
        seg_lines = _indent(seg, indent).splitlines()
        existing = next((n for n in scope if isinstance(n, type(d)) and getattr(n, "name", None) == d.name), None)
        if existing:
            ea, eb = _span(existing)
            edits.append((ea - 1, eb, seg_lines))
        else:
            appends.extend([""] + seg_lines)
    for start, end, new in sorted(edits, reverse=True):
        lines[start:end] = new
    if appends:
        if cls:
            # recompute class end after edits
            tree2 = ast.parse("\n".join(lines) + "\n")
            c2 = next(n for n in tree2.body if isinstance(n, ast.ClassDef) and n.name == cls.name)
            lines[c2.end_lineno:c2.end_lineno] = appends
        else:
            lines += [""] + appends
    have = {line.strip() for line in lines}
    new_imports = [i for i in imports if i and i.strip() not in have]
    if new_imports:
        pos = 0
        for i, line in enumerate(lines):
            if line.startswith(("import ", "from ")):
                pos = i + 1
        lines[pos:pos] = new_imports
    out = "\n".join(lines).rstrip("\n") + "\n"
    try:
        ast.parse(out)
    except SyntaxError:
        return None
    return out


def opcodes(old: str, new: str):
    a, b = old.splitlines(keepends=True), new.splitlines(keepends=True)
    return a, b, [op for op in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()]


def hunks(old: str, new: str) -> list[dict]:
    a, b, ops = opcodes(old, new)
    out = []
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            continue
        out.append({"index": len(out), "old_start": i1 + 1, "context_before": [x.rstrip("\n") for x in a[max(0, i1 - 2):i1]],
                    "old_lines": [x.rstrip("\n") for x in a[i1:i2]], "new_lines": [x.rstrip("\n") for x in b[j1:j2]],
                    "context_after": [x.rstrip("\n") for x in a[i2:i2 + 2]]})
    return out


def apply_hunks(old: str, new: str, accepted: set[int]) -> str:
    a, b, ops = opcodes(old, new)
    out: list[str] = []
    idx = 0
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            out += a[i1:i2]
        else:
            out += b[j1:j2] if idx in accepted else a[i1:i2]
            idx += 1
    return "".join(out)
