"""Run pytest / python on a copy of session files. Local convenience, NOT a security boundary."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from unidiff import PatchSet

from app.settings import settings

MAX_OUT = 50_000


def _limits():  # pragma: no cover - runs in the child
    try:
        import resource

        cpu = max(5, settings.sandbox_timeout_sec)
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
        resource.setrlimit(resource.RLIMIT_FSIZE, (20_000_000, 20_000_000))
        try:
            resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
        except (ValueError, OSError):
            pass  # macOS often refuses RLIMIT_AS
    except Exception:
        pass


def _env(workdir: str) -> dict[str, str]:
    return {
        "PATH": "/usr/bin:/bin:/usr/local/bin",
        "PYTHONPATH": workdir,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": "0",
        "HOME": workdir,
    }


def write_tree(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        rel = rel.lstrip("/")
        if ".." in Path(rel).parts:
            raise ValueError(f"bad path {rel!r}")
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)


def _truncate(s: str) -> str:
    return s if len(s) <= MAX_OUT else s[:MAX_OUT] + "\n... [truncated]"


def run_pytest(files: dict[str, str], test_paths: list[str], timeout: int | None = None) -> dict[str, Any]:
    timeout = timeout or settings.sandbox_timeout_sec
    with tempfile.TemporaryDirectory(prefix="gp_run_") as tmp:
        root = Path(tmp)
        write_tree(root, files)
        junit = root / ".gp_junit.xml"
        cmd = [sys.executable, "-m", "pytest", "-q", "--maxfail=20", "-p", "no:cacheprovider",
               f"--junitxml={junit}", "-o", "junit_family=xunit2", *test_paths]
        t0 = time.time()
        timed_out = False
        try:
            proc = subprocess.run(cmd, cwd=tmp, env=_env(tmp), capture_output=True, text=True,
                                  timeout=timeout, preexec_fn=_limits if os.name == "posix" else None)
            stdout = proc.stdout + proc.stderr
            code = proc.returncode
        except subprocess.TimeoutExpired as e:
            timed_out = True
            stdout = (e.stdout or "") if isinstance(e.stdout, str) else ""
            stdout += f"\n[timed out after {timeout}s]"
            code = -1
        results = _parse_junit(junit) if junit.exists() else []
    passed = [r["name"] for r in results if r["outcome"] == "passed"]
    failed = [r["name"] for r in results if r["outcome"] != "passed"]
    return {
        "results": results,
        "passed": passed,
        "failed": failed,
        "exit_code": code,
        "timed_out": timed_out,
        "collection_error": code not in (0, 1) and not timed_out,
        "stdout": _truncate(stdout),
        "duration_sec": round(time.time() - t0, 3),
    }


def _parse_junit(path: Path) -> list[dict[str, Any]]:
    out = []
    try:
        tree = ET.parse(path)
    except ET.ParseError:
        return out
    for tc in tree.iter("testcase"):
        name = tc.get("name", "")
        outcome, message = "passed", ""
        for tag in ("failure", "error"):
            el = tc.find(tag)
            if el is not None:
                outcome = "failed" if tag == "failure" else "error"
                message = (el.get("message") or "") + "\n" + (el.text or "")
        if tc.find("skipped") is not None:
            outcome = "skipped"
        out.append({"name": name, "classname": tc.get("classname", ""), "outcome": outcome,
                    "message": _truncate(message.strip())[:4000]})
    return out


def run_file(files: dict[str, str], path: str, timeout: int | None = None) -> dict[str, Any]:
    timeout = timeout or settings.sandbox_timeout_sec
    with tempfile.TemporaryDirectory(prefix="gp_file_") as tmp:
        write_tree(Path(tmp), files)
        try:
            proc = subprocess.run([sys.executable, path], cwd=tmp, env=_env(tmp), capture_output=True,
                                  text=True, timeout=timeout,
                                  preexec_fn=_limits if os.name == "posix" else None)
            return {"exit_code": proc.returncode, "stdout": _truncate(proc.stdout),
                    "stderr": _truncate(proc.stderr), "timed_out": False}
        except subprocess.TimeoutExpired:
            return {"exit_code": -1, "stdout": "", "stderr": f"[timed out after {timeout}s]",
                    "timed_out": True}


# ---- patches ---------------------------------------------------------------
_strip = re.compile(r"^[ab]/")


def apply_patch(files: dict[str, str], patch_text: str) -> dict[str, str]:
    """Apply a unified diff to an in-memory file map. Raises ValueError on context mismatch."""
    out = dict(files)
    for pf in PatchSet(patch_text):
        path = _strip.sub("", pf.target_file if pf.target_file != "/dev/null" else pf.source_file)
        src_lines = out.get(path, "").splitlines(keepends=True)
        if pf.is_removed_file:
            out.pop(path, None)
            continue
        result: list[str] = []
        cursor = 0
        for h in pf:
            start = max(h.source_start - 1, 0)
            result.extend(src_lines[cursor:start])
            idx = start
            for line in h:
                if line.is_context or line.is_removed:
                    have = src_lines[idx] if idx < len(src_lines) else None
                    if have is None or have.rstrip("\n") != line.value.rstrip("\n"):
                        raise ValueError(f"patch context mismatch in {path} at line {idx + 1}")
                    if line.is_context:
                        result.append(have)
                    idx += 1
                elif line.is_added:
                    v = line.value
                    result.append(v if v.endswith("\n") else v + "\n")
            cursor = idx
        result.extend(src_lines[cursor:])
        out[path] = "".join(result)
    return out
