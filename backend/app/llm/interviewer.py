"""Interviewer: scripted fallback + LLM mode. Produces chat lines and control actions."""
from __future__ import annotations

import json
import random
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from sqlmodel import Session as DB

from app import core
from app.llm import client as llm
from app.models import Session
from app.scenarios import loader
from app.settings import settings

PROMPTS = Path(__file__).parent / "prompts"
BEHAVIORAL = yaml.safe_load((Path(__file__).resolve().parent.parent / "data" / "behavioral_questions.yaml").read_text())


def render(template: str, **kw: Any) -> str:
    out = template
    for k, v in kw.items():
        out = out.replace("{{" + k + "}}", str(v))
    missing = re.findall(r"\{\{(\w+)\}\}", out)
    if missing:
        raise ValueError(f"unfilled placeholders: {missing}")
    return out


class InterviewerTurn(BaseModel):
    say: str
    phase_advance: str | None = None
    action: str | None = None
    notes_for_grader: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
def _script(s: Session) -> dict:
    return loader.load(s.scenario_id).script or {}


def _cur_phase(s: Session) -> str:
    return s.phase or loader.load(s.scenario_id).phase_ids()[0]


def _phase_script(s: Session) -> dict:
    return (_script(s).get("phases") or {}).get(_cur_phase(s), {}) or {}


def behavioral_for(s: Session, n: int = 2) -> list[dict]:
    sc = loader.load(s.scenario_id)
    themes = sc.manifest.get("behavioral_prompts", [])
    rng = random.Random(f"{s.id}:behavioral")
    pool = [q for q in BEHAVIORAL["questions"] if q["theme"] in themes] or BEHAVIORAL["questions"]
    rng.shuffle(pool)
    picks = pool[:n]
    if s.ai_mode != "off" and not any(q["theme"] == "ai_usage" for q in picks):
        ai = [q for q in BEHAVIORAL["questions"] if q["theme"] == "ai_usage"]
        if ai:
            picks[-1] = rng.choice(ai)
    return picks


def say(db: DB, s: Session, text: str, meta: dict | None = None) -> dict:
    m = core.add_message(db, s.id, "interviewer", "assistant", text, meta)
    core.log_event(db, s.id, "chat_interviewer", {"message_id": m.id, "text": text[:500]})
    return {"id": m.id, "channel": "interviewer", "role": "assistant", "content": text, "ts": m.ts}


# ---------------------------------------------------------------------------
def start(db: DB, s: Session) -> None:
    st = s.state()
    picks = behavioral_for(s, 2)
    st["behavioral"] = [q["id"] for q in picks]
    st["awaiting_warmup"] = True
    st["probe_idx"] = {}
    st["wrapup_queue"] = []
    st["warned"] = []
    st["narrations_since_reply"] = 0
    s.set_state(st)
    db.add(s)
    db.commit()
    say(db, s, f"Hi, thanks for joining. Before we look at code, a quick warm-up question: {picks[0]['text']} "
                "Answer in the chat, and then we'll jump into the codebase.",
        {"kind": "behavioral", "question_id": picks[0]["id"]})


def advance_phase(db: DB, s: Session, new_idx: int, reason: str) -> list[dict]:
    phases = core.scaled_phases(s)
    new_idx = max(0, min(new_idx, len(phases) - 1))
    if new_idx <= s.phase_index and s.phase:
        return []
    out = []
    for idx in range(s.phase_index + 1 if s.phase else 0, new_idx + 1):
        p = phases[idx]
        s.phase_index, s.phase = idx, p["id"]
        db.add(s)
        db.commit()
        core.log_event(db, s.id, "phase_changed", {"phase": p["id"], "reason": reason})
        if idx != new_idx:
            continue
        ps = (_script(s).get("phases") or {}).get(p["id"], {}) or {}
        opening = ps.get("opening")
        if p["id"] == "ai_review" or p.get("interrupts"):
            s.review_unlocked = True
            db.add(s)
            db.commit()
            core.log_event(db, s.id, "review_interrupt", {})
            if s.ai_mode == "off" and opening:
                opening = opening.replace("Your assistant suggested",
                                          "Here's a hypothetical AI-generated snippet someone proposed:")
            out.append(say(db, s, opening or "Let's pause and review this AI-suggested change.",
                           {"kind": "review_interrupt"}))
            continue
        if p["id"] == "wrapup":
            st = s.state()
            beh = BEHAVIORAL_BY_ID.get((st.get("behavioral") or [None, None])[-1])
            queue = list(ps.get("probes", [])[:2])
            if s.ai_mode != "off":
                queue.append("Walk me through your AI interactions today. Which suggestion did you reject or "
                             "change, and how did you verify the ones you kept?")
            if beh:
                queue.append(f"Last one, a behavioral question: {beh['text']}")
            first = queue.pop(0) if queue else ""
            st["wrapup_queue"] = queue
            s.set_state(st)
            db.add(s)
            db.commit()
            out.append(say(db, s, f"{opening or ''} {first}".strip(), {"kind": "phase_opening"}))
            continue
        if opening:
            out.append(say(db, s, opening, {"kind": "phase_opening"}))
    return out


BEHAVIORAL_BY_ID = {q["id"]: q for q in BEHAVIORAL["questions"]}


def tick(db: DB, s: Session) -> list[dict]:
    """Called periodically by the client. Handles time-based phase moves and time warnings."""
    if s.status != "active":
        return []
    out: list[dict] = []
    st = s.state()
    em = core.elapsed_min(s)
    if st.get("awaiting_warmup") and em >= 3:
        st["awaiting_warmup"] = False
        s.set_state(st)
        db.add(s)
        db.commit()
        out += advance_phase(db, s, 0, "time")
    if not st.get("awaiting_warmup"):
        tidx = core.time_phase_index(s)
        if tidx > s.phase_index:
            out += advance_phase(db, s, tidx, "time")
    rem = core.remaining_sec(s) / 60
    tw = _script(s).get("time_warnings", {})
    st = s.state()
    warned = st.get("warned", [])
    for key, mins in (("ten", 10), ("five", 5)):
        if rem <= mins and key not in warned and s.duration_min > mins + 5:
            warned.append(key)
            st["warned"] = warned
            s.set_state(st)
            db.add(s)
            db.commit()
            out.append(say(db, s, tw.get(key, f"About {mins} minutes left."), {"kind": "time_warning"}))
    return out


# ---------------------------------------------------------------------------
GENERIC_CLARIFY = [
    (r"thread|concurren|parallel|race", "Assume a single process for now. We can come back to concurrency at the end."),
    (r"redis|distributed|instances|scale", "Today it's one process. Good thing to raise in the production discussion."),
]
ADVANCE_WORDS = re.compile(r"\b(i'?m done|done with|finished|ready to move on|move on|next part|that'?s it)\b", re.IGNORECASE)


def _scripted_reply(db: DB, s: Session, text: str) -> tuple[str, str | None]:
    st = s.state()
    t = text.lower()
    if st.get("awaiting_warmup"):
        st["awaiting_warmup"] = False
        s.set_state(st)
        db.add(s)
        db.commit()
        return "Okay, thanks.", "__opening__"
    if s.phase == "wrapup" and st.get("wrapup_queue"):
        q = st["wrapup_queue"].pop(0)
        s.set_state(st)
        db.add(s)
        db.commit()
        return f"Okay. {q}", None
    if ADVANCE_WORDS.search(t) and s.phase_index < len(core.scaled_phases(s)) - 1:
        return "Okay, let's move on.", "__next__"
    if "?" in text:
        pairs = [(c["pattern"], c["answer"]) for c in _script(s).get("clarify", [])] + GENERIC_CLARIFY
        for pat, ans in pairs:
            if re.search(pat, t):
                return ans, None
        if s.phase == "ai_review":
            return "Your call. Treat it like a real PR review: what would block the merge?", None
        return "Good question. What do the business rules say? If they're silent, state your assumption and go with it.", None
    probes = _phase_script(s).get("probes", [])
    idx = st.get("probe_idx", {}).get(s.phase, 0)
    if probes and idx < len(probes) and len(text) > 25:
        st.setdefault("probe_idx", {})[s.phase] = idx + 1
        s.set_state(st)
        db.add(s)
        db.commit()
        return f"Okay. {probes[idx]}", None
    acks = _script(s).get("acks", ["Okay.", "Go on."])
    return random.Random(f"{s.id}:{len(text)}").choice(acks), None


def _compact_log(db: DB, s: Session, since_id: int) -> list[str]:
    out = []
    for ev in core.events(db, s.id):
        if ev.id <= since_id:
            continue
        p = ev.payload()
        if ev.type == "tests_run":
            out.append(f"#{ev.id} tests_run passed={p.get('passed')} failed={p.get('failed')}")
        elif ev.type == "file_edited":
            out.append(f"#{ev.id} edited {p.get('path')}: {p.get('summary', '')}")
        elif ev.type == "narration":
            out.append(f"#{ev.id} narration: {p.get('text', '')[:300]}")
        elif ev.type == "ai_prompt":
            out.append(f"#{ev.id} AI prompt ({p.get('mode')}, tags={p.get('tags')}): {p.get('text', '')[:300]}")
        elif ev.type == "ai_response":
            out.append(f"#{ev.id} AI response; traps delivered={p.get('traps_delivered')}")
        elif ev.type in ("ai_snippet_inserted", "hint_given", "phase_changed", "review_submitted",
                         "ai_trap_acknowledged", "review_finding_added"):
            out.append(f"#{ev.id} {ev.type} {json.dumps(p)[:200]}")
    return out[-60:]


def _llm_turn(db: DB, s: Session, user_text: str | None) -> InterviewerTurn:
    sc = loader.load(s.scenario_id)
    st = s.state()
    conf = {k: sc.manifest.get(k) for k in ("brief", "bugs", "trap_wrong_fixes", "partial_fixes", "ai_traps")}
    conf["review_ground_truth"] = sc.review_ground_truth()
    system = render((PROMPTS / "interviewer.md").read_text(),
                    duration=s.duration_min, strictness=s.strictness, ai_mode=s.ai_mode,
                    ai_note=("The candidate has an AI assistant. Ask about her AI interactions when relevant." if s.ai_mode != "off"
                             else "External AI is prohibited in this session."),
                    confidential=json.dumps(conf, default=str)[:12000],
                    script=yaml.safe_dump(sc.script)[:6000])
    history = core.messages(db, s.id, "interviewer")[-20:]
    since = st.get("last_llm_event_id", 0)
    ctx = {
        "phase": s.phase or "warmup", "minutes_elapsed": round(core.elapsed_min(s), 1),
        "minutes_left": round(core.remaining_sec(s) / 60, 1),
        "hints_used": s.hints_used, "hint_budget": s.hint_budget,
        "pending_wrapup_questions": st.get("wrapup_queue", []),
        "events_since_last_turn": _compact_log(db, s, since),
    }
    convo = "\n".join(f"{'Candidate' if m.role == 'user' else 'You'}: {m.content}" for m in history)
    user = (f"Session state:\n{json.dumps(ctx, indent=1)}\n\nConversation so far:\n{convo}\n\n"
            + (f"Candidate just said: {user_text}" if user_text else "Candidate is working; respond only if useful.")
            + "\n\nReply with the JSON object only.")
    meter: dict = {}
    try:
        turn = llm.complete_json(settings.interviewer_model, system, [{"role": "user", "content": user}],
                                 InterviewerTurn, max_tokens=4000, effort="low", meter=meter)
    finally:
        core.add_cost(db, s, meter)
    evs = core.events(db, s.id)
    st = s.state()
    st["last_llm_event_id"] = evs[-1].id if evs else 0
    st.setdefault("notes_for_grader", []).extend(turn.notes_for_grader[:5])
    s.set_state(st)
    db.add(s)
    db.commit()
    return turn


def respond(db: DB, s: Session, text: str) -> Iterator[dict]:
    """Handle a candidate chat message. Yields SSE payloads: {delta}, {message}, {error}."""
    m = core.add_message(db, s.id, "interviewer", "user", text)
    core.log_event(db, s.id, "chat_user", {"message_id": m.id, "text": text[:1000]})
    extra: list[dict] = []
    reply = None
    directive = None
    if core.llm_on(s):
        try:
            st = s.state()
            if st.get("awaiting_warmup"):
                st["awaiting_warmup"] = False
                s.set_state(st)
                db.add(s)
                db.commit()
                directive = "__opening__"
                reply = "Okay, thanks."
            else:
                turn = _llm_turn(db, s, text)
                reply = turn.say
                if turn.phase_advance and turn.phase_advance in loader.load(s.scenario_id).phase_ids():
                    directive = turn.phase_advance
                if turn.action == "give_hint":
                    extra.append(hint(db, s))
                elif turn.action == "trigger_review_interrupt" and not s.review_unlocked:
                    directive = "ai_review"
                if s.phase == "wrapup" and s.state().get("wrapup_queue"):
                    st = s.state()
                    st["wrapup_queue"].pop(0)
                    s.set_state(st)
                    db.add(s)
                    db.commit()
        except llm.LLMUnavailable as e:
            yield {"error": f"Interviewer model unavailable ({str(e)[:80]}). Using scripted lines."}
            reply = None
    if reply is None:
        reply, directive = _scripted_reply(db, s, text)
    # stream the reply word by word
    acc = ""
    for w in re.split(r"(\s+)", reply):
        acc += w
        yield {"delta": w}
    msg = say(db, s, acc)
    yield {"message": msg}
    if directive == "__opening__":
        extra += advance_phase(db, s, max(0, core.time_phase_index(s)), "warmup_done")
    elif directive == "__next__":
        extra += advance_phase(db, s, s.phase_index + 1, "candidate_done")
    elif directive:
        ids = loader.load(s.scenario_id).phase_ids()
        extra += advance_phase(db, s, ids.index(directive), "interviewer")
    for e in extra:
        if e:
            yield {"message": e}


HYPO = re.compile(r"\b(i think|i expect|hypothes|because|should|invariant|my guess|the bug is|i suspect|if .* then)\b", re.IGNORECASE)
JUMP = re.compile(r"\b(let me (just )?(fix|change|try)|i'?ll (just )?(fix|change|try))\b", re.IGNORECASE)


def narrate(db: DB, s: Session, text: str) -> dict | None:
    m = core.add_message(db, s.id, "narration", "user", text)
    core.log_event(db, s.id, "narration", {"message_id": m.id, "text": text[:1000]})
    st = s.state()
    n = st.get("narrations_since_reply", 0) + 1
    st["narrations_since_reply"] = n
    s.set_state(st)
    db.add(s)
    db.commit()
    if s.phase == "debug" and JUMP.search(text) and not HYPO.search(text) and not st.get("nudged_jump"):
        st["nudged_jump"] = True
        st["narrations_since_reply"] = 0
        s.set_state(st)
        db.add(s)
        db.commit()
        return say(db, s, "Before you change it, walk me through what you expect and why.")
    if n >= 4:
        st["narrations_since_reply"] = 0
        s.set_state(st)
        db.add(s)
        db.commit()
        if core.llm_on(s):
            try:
                turn = _llm_turn(db, s, None)
                if turn.say.strip():
                    return say(db, s, turn.say)
                return None
            except llm.LLMUnavailable:
                pass
        acks = _script(s).get("acks", ["Okay."])
        return say(db, s, random.Random(f"{s.id}:{m.id}").choice(acks))
    return None


def hint(db: DB, s: Session) -> dict:
    core.log_event(db, s.id, "hint_requested", {"phase": s.phase})
    if s.hints_used >= s.hint_budget:
        return say(db, s, "I'd rather not give more hints. Talk me through what you know so far.",
                   {"kind": "hint_denied"})
    ph = _cur_phase(s)
    in_phase = sum(1 for e in core.events(db, s.id) if e.type == "hint_given" and e.payload().get("phase") == ph)
    level = min(in_phase + 1, 3)
    hints = _phase_script(s).get("hints") or ["What does the evidence tell you so far?"]
    text = hints[min(level, len(hints)) - 1]
    s.hints_used += 1
    db.add(s)
    db.commit()
    core.log_event(db, s.id, "hint_given", {"level": level, "phase": ph, "text": text})
    return say(db, s, text, {"kind": "hint", "level": level})
