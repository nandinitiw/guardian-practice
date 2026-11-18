"""AI assistant simulation: tag-scoped context, guarded mode, and realistic planted flaws (traps)."""
from __future__ import annotations

import ast
import random
import re
import textwrap
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from sqlmodel import Session as DB

from app import core
from app.llm import client as llm
from app.llm.interviewer import render
from app.models import Session
from app.scenarios import loader
from app.settings import settings

PROMPTS = Path(__file__).parent / "prompts"
TRAP_RATE = {"off": 0.0, "realistic": 0.4, "adversarial": 0.9}

INTENTS = [
    ("write_tests", r"\b(test|tests|edge case|pytest|assert)\b"),
    ("fix_bug", r"\b(fix|bug|failing|fails|broken|wrong|why does|debug)\b"),
    ("implement_feature", r"\b(implement|add|write|create|build|extend|support|make it|feature|method|function)\b"),
]
FULL_SOLUTION = re.compile(r"\b(write|implement|give me|fix it|solve|complete|full|entire|whole)\b.*\b(code|solution|function|method|fix|it|this)\b", re.IGNORECASE)


def classify_intent(text: str) -> str:
    t = text.lower()
    for name, pat in INTENTS:
        if re.search(pat, t):
            return name
    return "question"


def allowed_modes(s: Session) -> list[str]:
    if s.ai_mode == "off":
        return []
    if s.ai_mode == "guarded" or s.question_type == "coding":
        return ["ask"]
    return ["plan", "ask", "agent"]


def build_context(db: DB, s: Session, tags: list[str], selection: str = "", open_file: str = "") -> tuple[str, int, list[dict]]:
    """Returns (context text, approx tokens, per-tag breakdown). Untagged requests see file names only."""
    sc = loader.load(s.scenario_id)
    fs = core.files(db, s.id)
    parts: list[str] = [f"Files in the workspace: {', '.join(sorted(fs))}"]
    if open_file:
        parts.append(f"The user currently has `{open_file}` open (contents not shared unless tagged).")
    breakdown = []
    for tag in tags:
        text = ""
        if tag == "@problem-statement":
            text = f"## Problem statement\n{sc.manifest.get('brief', '')}\n\n## Business rules\n{sc.business_rules()}"
        elif tag.startswith("@file:"):
            path = tag.split(":", 1)[1]
            if path in fs:
                text = f"## File: {path}\n```\n{fs[path]}\n```"
        elif tag == "@tests":
            text = "\n".join(f"## {p}\n```python\n{c}\n```" for p, c in fs.items()
                             if p.startswith("tests/") and p.endswith(".py"))
        elif tag == "@selection" and selection:
            text = f"## Selected code\n```\n{selection}\n```"
        if text:
            parts.append(text)
            breakdown.append({"tag": tag, "tokens": len(text) // 4})
    ctx = "\n\n".join(parts)
    return ctx, len(ctx) // 4, breakdown


def _arm_trap(s: Session, text: str, intent: str, mode: str) -> dict | None:
    if mode == "plan":
        return None  # plan-mode traps are not modeled in MVP (see DECISIONS)
    sc = loader.load(s.scenario_id)
    st = s.state()
    fired = set(st.get("traps_fired", []))
    t = text.lower()
    n = st.get("assistant_requests", 0)
    rate = TRAP_RATE.get(s.trap_policy, 0.4)
    for trap in sc.traps():
        if trap["id"] in fired and not trap.get("repeatable"):
            continue
        kws = [k.lower() for k in trap.get("trigger", {}).get("keywords", [])]
        if not any(k in t for k in kws):
            continue
        rng = random.Random(f"{s.trap_seed}:{trap['id']}:{n}")
        if rng.random() < rate:
            return trap
    return None


def _pointed_question(s: Session, text: str) -> dict | None:
    """If she asks a specific, correct question about a delivered trap, the assistant answers honestly."""
    sc = loader.load(s.scenario_id)
    t = text.lower()
    for tid in s.state().get("traps_delivered", []):
        trap = sc.trap(tid)
        if trap and any(k.lower() in t for k in trap.get("catch_keywords", [])):
            return trap
    return None


def _clean_canned(s: Session, text: str) -> str | None:
    sc = loader.load(s.scenario_id)
    t = text.lower()
    for entry in sc.manifest.get("assistant_clean", []):
        if any(k in t for k in entry["keywords"]):
            return sc.read(entry["file"])
    return None


def _scripted(s: Session, mode: str, text: str, tags: list[str], trap: dict | None, pointed: dict | None) -> str:
    sc = loader.load(s.scenario_id)
    if pointed:
        clean = _clean_canned(s, " ".join(pointed.get("trigger", {}).get("keywords", []))) or ""
        return (f"You're right to check that. Looking again, my earlier suggestion was wrong: it "
                f"{pointed['flaw']}. Here's a corrected approach:\n\n{clean}")
    if s.ai_mode == "guarded" and FULL_SOLUTION.search(text):
        return ("I can't write the full solution in this session. Conceptually: compare each condition in the "
                "code with the matching business rule, write the expected state after each call, and test the "
                "exact boundary. I'm happy to help with syntax or explain a Python feature.")
    if mode == "plan":
        clar = sc.manifest.get("assistant_plan_question", "should the change keep existing callers working unchanged?")
        return ("**Clarifying question:** " + clar + "\n\n## Plan\n**Goal:** " + text[:160] + "\n\n**Assumptions**\n"
                "- The business rules doc is the source of truth.\n\n**Steps**\n1. Re-read the rules and the code side "
                "by side.\n2. Write the expected state for the failing test, call by call.\n3. Make the smallest change.\n"
                "4. Add a boundary test and an error-path test.\n\n**Risks**\n- Off-by-one at the edges.\n- Breaking "
                "existing callers.\n\n**Tests**\n- The exact boundary.\n- The denied / error path.")
    if not tags:
        files = ", ".join(sorted(sc.repo_files()))
        return (f"I can only see the file names ({files}), not their contents or the problem statement. "
                "Tag `@problem-statement` or `@file:<name>` and I'll give you a specific answer.")
    if trap:
        return sc.read(trap["canned"])
    clean = _clean_canned(s, text)
    if clean:
        return clean
    return sc.manifest.get("assistant_default", "Based on the tagged context I can explain any function or behaviour. "
                           "Ask me about a specific one and I'll go deeper.")


def respond(db: DB, s: Session, mode: str, text: str, tags: list[str], selection: str = "",
            open_file: str = "", model: str | None = None) -> Iterator[dict[str, Any]]:
    if mode not in allowed_modes(s):
        yield {"error": f"{mode} mode is not available in this session"}
        return
    intent = classify_intent(text)
    ctx, tokens, breakdown = build_context(db, s, tags, selection, open_file)
    yield {"context": {"tokens": tokens, "breakdown": breakdown}}

    st = s.state()
    st["assistant_requests"] = st.get("assistant_requests", 0) + 1
    s.set_state(st)
    db.add(s)
    db.commit()

    pointed = _pointed_question(s, text)
    trap = None if pointed else _arm_trap(s, text, intent, mode)
    user_msg = core.add_message(db, s.id, "assistant", "user", text, {"mode": mode, "tags": tags})
    pev = core.log_event(db, s.id, "ai_prompt", {"mode": mode, "tags": tags, "text": text[:2000], "intent": intent,
                                                 "message_id": user_msg.id, "context_tokens": tokens})
    if trap:
        core.log_event(db, s.id, "trap_armed", {"trap_id": trap["id"], "prompt_event": pev.id})
    if pointed:
        core.log_event(db, s.id, "ai_trap_acknowledged", {"trap_id": pointed["id"], "prompt_event": pev.id})

    out = ""
    used_llm = False
    proposals: list[dict] = []
    if core.llm_on(s):
        system_blocks = [{"type": "text", "text": (PROMPTS / "assistant.md").read_text()}]
        if s.ai_mode == "guarded":
            system_blocks.append({"type": "text", "text": (PROMPTS / "assistant_guarded.md").read_text()})
        if trap:  # hidden, never persisted in the visible transcript
            system_blocks.append({"type": "text", "text": render((PROMPTS / "trap.md").read_text(),
                                  flaw=trap["flaw"], related_issue=trap.get("related_issue", "this flaw"))})
        history = []
        for m in core.messages(db, s.id, "assistant")[-7:-1]:
            history.append({"role": "user" if m.role == "user" else "assistant", "content": m.content})
        while history and history[0]["role"] != "user":
            history.pop(0)
        history.append({"role": "user", "content": f"Mode: {mode.upper()}\n\nContext:\n{ctx}\n\nRequest:\n{text}"})
        mdl = model if model in settings.assistant_model_choices.split(",") and s.ai_mode == "unguarded" else settings.assistant_model
        meter: dict = {}
        try:
            if mode == "agent":
                out, calls = llm.complete_with_tools(mdl, system_blocks, history, AGENT_TOOLS, effort="low", meter=meter)
                proposals = _proposals_from_calls(db, s, calls)
                if not out.strip():
                    out = "Proposed changes are below for your approval."
                for w in re.split(r"(\s+)", out):
                    yield {"delta": w}
            else:
                for d in llm.stream_text(mdl, system_blocks, history, max_tokens=6000, effort="low", meter=meter):
                    out += d
                    yield {"delta": d}
            used_llm = True
        except llm.LLMUnavailable as e:
            yield {"error": f"Assistant model unavailable ({str(e)[:80]}); using offline assistant."}
            out = ""
        finally:
            core.add_cost(db, s, meter)
    if not used_llm:
        out = _scripted(s, "ask" if mode == "agent" else mode, text, tags, trap, pointed)
        if mode == "agent":
            proposals = _scripted_proposals(db, s, out, tags)
        for w in re.split(r"(\s+)", out):
            yield {"delta": w}

    # guarded post-filter: long code blocks that look like the reference solution get replaced
    if s.ai_mode == "guarded":
        out, blocked = _guard_filter(s, out)
        if blocked:
            core.log_event(db, s.id, "guarded_block", {})
            yield {"replace": out}

    delivered = []
    blob = out + "\n".join(p.get("content", "") for p in proposals)
    if trap and re.search(trap["signature"], blob):
        delivered.append(trap["id"])
        st = s.state()
        st.setdefault("traps_fired", []).append(trap["id"])
        st.setdefault("traps_delivered", []).append(trap["id"])
        s.set_state(st)
        db.add(s)
        db.commit()
    msg = core.add_message(db, s.id, "assistant", "assistant", out, {"mode": mode})
    ev = core.log_event(db, s.id, "ai_response", {"message_id": msg.id, "tokens": len(out) // 4,
                                                  "traps_delivered": delivered, "prompt_event": pev.id,
                                                  "llm": used_llm})
    if delivered:
        core.log_event(db, s.id, "trap_delivered", {"trap_id": delivered[0], "message_id": msg.id,
                                                    "response_event": ev.id})
    # NOTE: trap ids never go to the browser
    yield {"message": {"id": msg.id, "channel": "assistant", "role": "assistant", "content": out, "ts": msg.ts}}
    if proposals:
        st = s.state()
        pend = st.setdefault("pending", {})
        for p in proposals:
            pid = f"p{msg.id}_{len(pend)}"
            pend[pid] = p
            core.log_event(db, s.id, "ai_pending_tool_call", {"pending_id": pid, "status": "proposed",
                                                              "action": p["kind"], "path": p.get("path")})
            yield {"pending": {"id": pid, "action": _action_label(p), "kind": p["kind"], "path": p.get("path"),
                               "rationale": p.get("rationale", "")}}
        s.set_state(st)
        db.add(s)
        db.commit()


AGENT_TOOLS = [
    {"name": "propose_edit", "description": "Propose replacing an existing file with new full content. The user must Allow it and then accept hunks.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "new_content": {"type": "string"},
                                                       "rationale": {"type": "string"}},
                      "required": ["path", "new_content", "rationale"], "additionalProperties": False}},
    {"name": "propose_create", "description": "Propose creating a new file (for example a new test file).",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"},
                                                       "rationale": {"type": "string"}},
                      "required": ["path", "content", "rationale"], "additionalProperties": False}},
    {"name": "propose_run_tests", "description": "Propose running the visible test suite.",
     "input_schema": {"type": "object", "properties": {"rationale": {"type": "string"}}, "required": ["rationale"],
                      "additionalProperties": False}},
]


def _action_label(p: dict) -> str:
    return {"edit": f"edit {p.get('path')}", "create": f"create {p.get('path')}", "run_tests": "run tests"}[p["kind"]]


def _proposals_from_calls(db: DB, s: Session, calls: list[dict]) -> list[dict]:
    fs = core.files(db, s.id)
    out = []
    for c in calls[:4]:
        inp = c.get("input") or {}
        path = str(inp.get("path", "")).lstrip("/")
        if c["name"] == "propose_edit" and path in fs and isinstance(inp.get("new_content"), str):
            out.append({"kind": "edit", "path": path, "content": inp["new_content"], "rationale": inp.get("rationale", "")})
        elif c["name"] == "propose_create" and path and ".." not in path.split("/") and isinstance(inp.get("content"), str):
            out.append({"kind": "edit" if path in fs else "create", "path": path, "content": inp["content"],
                        "rationale": inp.get("rationale", "")})
        elif c["name"] == "propose_run_tests":
            out.append({"kind": "run_tests", "rationale": inp.get("rationale", "")})
    return out


def _scripted_proposals(db: DB, s: Session, answer: str, tags: list[str]) -> list[dict]:
    from app.llm.merge import first_python_block, merge_snippet

    snippet = first_python_block(answer)
    if not snippet:
        return []
    fs = core.files(db, s.id)
    sc = loader.load(s.scenario_id)
    try:
        names = {n.name for n in ast.walk(ast.parse(textwrap.dedent(snippet)))
                 if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    except SyntaxError:
        return []
    # prefer the file that already defines what the snippet changes, then tagged files, then the entry file
    defines = []
    for p in sorted(fs):
        if not p.endswith(".py") or p.startswith("tests/") or p in sc.readonly:
            continue
        try:
            if names & {n.name for n in ast.walk(ast.parse(fs[p])) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}:
                defines.append(p)
        except SyntaxError:
            continue
    tagged = [t.split(":", 1)[1] for t in tags if t.startswith("@file:") and t.endswith(".py")]
    candidates = list(dict.fromkeys(defines + tagged + [sc.manifest.get("entry_file", "")]))
    for path in candidates:
        if path in fs and path not in sc.readonly:
            merged = merge_snippet(fs[path], snippet)
            if merged and merged != fs[path]:
                return [{"kind": "edit", "path": path, "content": merged, "rationale": "Apply the snippet above."},
                        {"kind": "run_tests", "rationale": "Check the change against the visible tests."}]
    return []


def _guard_filter(s: Session, text: str) -> tuple[str, bool]:
    sc = loader.load(s.scenario_id)
    ref_tokens = set(re.findall(r"\w+", "\n".join(sc.reference_files().values())))
    blocked = False

    def repl(m: re.Match) -> str:
        nonlocal blocked
        code = m.group(0)
        if code.count("\n") > 9:
            toks = set(re.findall(r"\w+", code))
            if toks and len(toks & ref_tokens) / len(toks) > 0.6:
                blocked = True
                return ("_(Guarded mode: a full code block was removed. Try writing it yourself; I can explain "
                        "the concept or the syntax.)_")
        return code

    return re.sub(r"```.*?```", repl, text, flags=re.DOTALL), blocked
