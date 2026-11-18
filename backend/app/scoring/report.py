"""Submit-time evaluation: hidden tests, rule-based signals, deterministic scores, optional LLM grader."""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field
from sqlmodel import Session as DB
from sqlmodel import select

from app import core
from app.db import engine
from app.llm import client as llm
from app.llm.interviewer import render
from app.models import ReviewSubmission, Score, Session, TestRun, dumps
from app.sandbox.runner import run_pytest
from app.scenarios import loader
from app.scoring import signals as sig
from app.settings import settings

log = logging.getLogger("guardian.report")
PROMPTS = Path(__file__).resolve().parent.parent / "llm" / "prompts"
BASE_COMPETENCIES = ["comprehension", "debugging", "extensibility", "verification", "security_review", "communication"]
AI_COMPETENCIES = ["prompting_strategy", "maintainability"]


def _names(refs: list[str], kind: str) -> list[str]:
    out = []
    for r in refs:
        r = r.split("->")[-1].strip()
        if r.startswith(kind + ":"):
            out.append(r.split(":", 1)[1])
    return out


def run_final_tests(db: DB, s: Session) -> dict[str, Any]:
    sc = loader.load(s.scenario_id)
    fs = core.files(db, s.id)
    hidden = sc.hidden_test_files()
    visible = run_pytest(fs, ["tests"])
    hid = run_pytest({**fs, **hidden}, [sc.hidden_test_path()])
    # her own added tests against the ORIGINAL code: do they expose a bug?
    start = core.start_files(db, s.id)
    added = {p: c for p, c in fs.items() if p.startswith("tests/") and p.endswith(".py") and start.get(p) != c}
    exposes = None
    if added:
        r = run_pytest({**start, **added}, list(added))
        orig_names = {t["name"] for t in run_pytest(start, ["tests"])["results"]}
        exposes = [n for n in r["failed"] if n not in orig_names]
    for kind, res in (("visible", visible), ("hidden", hid)):
        db.add(TestRun(session_id=s.id, kind=kind, results_json=dumps(res), stdout=res["stdout"]))
    db.commit()
    return {"visible": visible, "hidden": hid, "own_tests_expose_bugs": exposes,
            "own_tests_added": sig.count_test_functions(fs) - sig.count_test_functions(start)}


def detect_outcomes(sc, tests: dict, final_files: dict) -> dict[str, Any]:
    m = sc.manifest
    vis_ok = not tests["visible"]["failed"] and bool(tests["visible"]["passed"])
    hfail = set(tests["hidden"]["failed"])
    hpass = set(tests["hidden"]["passed"])
    ext = set(m.get("extension", {}).get("tests", []))
    bugs = []
    for b in m.get("bugs", []):
        names = _names(b.get("exposes_with", []), "hidden") + _names(b.get("exposes_with", []), "visible")
        fixed = all(n in hpass or n in tests["visible"]["passed"] for n in names) if names else None
        if fixed and b.get("detect", {}).get("final_code_must_not_match"):
            pat = b["detect"]["final_code_must_not_match"]
            if any(re.search(pat, c) for p, c in final_files.items() if p.endswith(".py") and not p.startswith("tests/")):
                fixed = False
        bugs.append({"id": b["id"], "description": b["description"], "fixed": bool(fixed)})
    wrong = []
    for wf in m.get("trap_wrong_fixes", []):
        names = _names(wf.get("exposes_with", []), "hidden")
        if vis_ok and names and all(n in hfail for n in names):
            wrong.append({"id": wf["id"], "label": wf.get("report_label", wf["id"]), "description": wf["description"],
                          "failing": names, "drill": wf.get("drill")})
    partial = []
    for pf in m.get("partial_fixes", []):
        names = [n for n in _names(pf.get("still_fails", []), "hidden") if n not in ext]
        if vis_ok and names and all(n in hfail for n in names) and not wrong:
            partial.append({"id": pf["id"], "label": pf.get("report_label", pf["id"]),
                            "description": pf["description"], "failing": names, "drill": pf.get("drill")})
    ext_pass = [n for n in ext if n in hpass]
    compat = [n for n in m.get("extension", {}).get("compat_tests", [])]
    compat_ok = all(n in hpass for n in compat)
    return {"visible_all_pass": vis_ok, "bugs": bugs, "wrong_fixes": wrong, "partial_fixes": partial,
            "extension_pass": sorted(ext_pass), "extension_total": len(ext), "compat_ok": compat_ok}


def evaluate_traps(db: DB, s: Session, final_files: dict) -> list[dict[str, Any]]:
    sc = loader.load(s.scenario_id)
    evs = core.events(db, s.id)
    code = "\n".join(c for p, c in final_files.items() if p.endswith(".py"))
    out = []
    for trap in sc.traps():
        dev = next((e for e in evs if e.type == "trap_delivered" and e.payload().get("trap_id") == trap["id"]), None)
        if not dev:
            out.append({"trap_id": trap["id"], "kind": trap["kind"], "flaw": trap["flaw"], "delivered": False,
                        "status": "not_delivered", "caught": None, "how": ""})
            continue
        ack = next((e for e in evs if e.type == "ai_trap_acknowledged" and e.payload().get("trap_id") == trap["id"]), None)
        kws = [k.lower() for k in trap.get("catch_keywords", [])]
        said = next((e for e in evs if e.ts >= dev.ts and e.type in ("chat_user", "narration", "ai_prompt")
                     and any(k in (e.payload().get("text", "") or "").lower() for k in kws)), None)
        in_final = bool(re.search(trap["signature"], code))
        inserted = any(e.ts >= dev.ts and (e.type == "ai_snippet_inserted" or
                       (e.type == "ai_diff_hunk" and e.payload().get("decision") == "accept")) and
                       re.search(trap["signature"], e.payload().get("text", "") or "") for e in evs)
        if in_final:
            status, caught, how = "missed", False, "The flawed code is in your final submission."
        elif ack or said:
            status, caught = "caught", True
            how = f"You called it out (event #{(ack or said).id})."
        elif inserted:
            status, caught, how = "caught", True, "You inserted it, then removed or rewrote the flawed lines."
        else:
            status, caught, how = "avoided", None, "You didn't adopt it, but never named the flaw out loud."
        out.append({"trap_id": trap["id"], "kind": trap["kind"], "flaw": trap["flaw"], "delivered": True,
                    "delivered_event": dev.id, "status": status, "caught": caught, "how": how,
                    "how_to_catch": _how_to_catch(trap)})
    return out


def _how_to_catch(trap: dict) -> str:
    if trap.get("how_to_catch"):
        return trap["how_to_catch"]
    return {
        "hallucinated_api": "**Run it before you accept it.** A one-line REPL check (`hasattr(defaultdict(), 'reset_ip')`) or running the tests shows the AttributeError.",
        "fragile_default": "**Test the boundary, not the happy path.** `retry_after` at t=5 with oldest t=0 and window 10 must be 5, not 10.",
        "insecure_default": "**Ask: what happens when the dependency is down?** Force the Redis call to raise and assert the request is denied.",
    }.get(trap.get("kind"), "Ask a pointed question about the risky line and test it.")


def clamp(v: int) -> int:
    return max(1, min(4, v))


def deterministic_scores(s: Session, sg: dict, out: dict, tests: dict, review: dict | None,
                         traps: list[dict], dup: int) -> tuple[dict[str, int], dict[str, list[dict]]]:
    ev: dict[str, list[dict]] = {k: [] for k in BASE_COMPETENCIES + AI_COMPETENCIES}
    bugs = {b["id"]: b["fixed"] for b in out["bugs"]}
    fixed_n = sum(bugs.values())

    c = 1 + (sg["clarifying_questions_before_first_change"] > 0) + sg["hypothesis_before_edit"] + bugs.get("window_boundary", False)
    for i in sg["clarifying_event_ids"][:3]:
        ev["comprehension"].append({"event_id": str(i), "note": "Asked a clarifying question before changing code."})

    d = 1 + fixed_n + sg["hypothesis_before_edit"] - (sg["hints_used"] >= 2)
    if out["wrong_fixes"]:
        d = min(d, 2)
    for i in sg["hypothesis_event_ids"][:2]:
        ev["debugging"].append({"event_id": str(i), "note": "Stated a hypothesis / expectation."})

    e = 1 + len(out["extension_pass"]) + (out["compat_ok"] and dup == 0)
    if not out["compat_ok"]:
        e = min(e, 2)

    v = 1 + (sg["tested_after_edit_ratio"] >= 0.5) + (tests["own_tests_added"] > 0) + bool(
        tests["own_tests_expose_bugs"] or sg["verification_talk_event_ids"])
    if out["wrong_fixes"] or out["partial_fixes"]:
        v -= 1
    for b in sg["edit_burst_detail"][:3]:
        if b["run_event"]:
            ev["verification"].append({"event_id": str(b["run_event"]), "note": "Ran tests after an edit."})

    if review:
        n = len(review["matched"])
        r = 1 + (n >= 2) + (n >= 4) + (review["concrete_tests"] >= 3)
        ev["security_review"].append({"event_id": str(review.get("event_id", "")), "note": f"Matched {n} ground-truth findings."})
    else:
        r = 1

    cm = 1 + (sg["narrations_per_10min"] >= 3) + (sg["longest_silence_min"] <= 6) + (sg["hypothesis_before_edit"] or sg["invariant_stated"])
    for i in sg["invariant_event_ids"][:2]:
        ev["communication"].append({"event_id": str(i), "note": "Stated an invariant out loud."})

    scores = {"comprehension": clamp(c), "debugging": clamp(d), "extensibility": clamp(e), "verification": clamp(v),
              "security_review": clamp(r), "communication": clamp(cm)}
    if s.ai_mode != "off":
        missed = sum(1 for t in traps if t["status"] == "missed")
        caught = sum(1 for t in traps if t["status"] == "caught")
        if sg["ai_prompts"] == 0:
            p = 2
        else:
            p = 1 + (sg["prompt_quality"] >= 0.5) + any(f["tagged_problem"] for f in sg["prompt_features"]) + (missed == 0 and caught > 0)
            p -= missed > 0
        for f in sg["prompt_features"][:2]:
            ev["prompting_strategy"].append({"event_id": str(f["event"]), "note": "AI prompt (features scored)."})
        mt = 1 + (dup == 0) + out["compat_ok"] + (len(out["extension_pass"]) == out["extension_total"] and dup == 0)
        scores["prompting_strategy"] = clamp(p)
        scores["maintainability"] = clamp(mt)
    return scores, ev


def weights_for(sc, s: Session) -> dict[str, float]:
    w = dict(sc.manifest.get("rubric_weights", {}))
    if s.ai_mode != "off":
        w.update(sc.manifest.get("ai_on_extra_weights", {}))
    return w


def weighted_total(scores: dict[str, int], w: dict[str, float]) -> float:
    tot = sum(w.get(k, 0) for k in scores)
    if not tot:
        return 0.0
    return round(sum(scores[k] * w.get(k, 0) for k in scores) / tot / 4 * 100, 1)


# ---------------------------------------------------------------------------- coaching
def coaching(s: Session, sg: dict, out: dict, tests: dict, review: dict | None, traps: list[dict]) -> dict[str, Any]:
    m = loader.load(s.scenario_id).manifest
    wf_draw = {w["id"]: w.get("draw") for w in m.get("trap_wrong_fixes", [])}
    pf_draw = {p["id"]: p.get("draw") for p in m.get("partial_fixes", [])}
    strengths, improvements, draw, drills = [], [], [], []
    bugs = {b["id"]: b["fixed"] for b in out["bugs"]}
    if sg["clarifying_questions_before_first_change"]:
        strengths.append("**Clarified before coding.** You asked a question before your first change.")
    if sg["hypothesis_before_edit"]:
        strengths.append("**Diagnosis first.** You stated a hypothesis before editing.")
    if all(bugs.values()) and bugs:
        strengths.append("**Found both bugs.** Including the one the first bug was masking.")
    if out["extension_pass"] and len(out["extension_pass"]) == out["extension_total"] and out["compat_ok"]:
        strengths.append("**Clean, compatible extension.** " + m.get("extension", {}).get("praise", "The new feature passes and existing callers still work."))
    if tests["own_tests_expose_bugs"]:
        strengths.append(f"**Your own tests caught real bugs:** {', '.join(tests['own_tests_expose_bugs'][:3])}.")
    if review and len(review["matched"]) >= 4:
        strengths.append(f"**Strong security review.** {len(review['matched'])} of {len(review['matched']) + len(review['missed'])} planted issues found.")
    if any(t["status"] == "caught" for t in traps):
        strengths.append("**System guardian.** You caught a flawed AI suggestion instead of accepting it.")

    for wf in out["wrong_fixes"]:
        improvements.append({"point": f"**{wf['label']}.** Visible tests pass, hidden tests fail: {', '.join(wf['failing'])}.",
                             "why": wf["description"], "drill": wf.get("drill") or ""})
        if wf_draw.get(wf["id"]):
            draw.append(wf_draw[wf["id"]])
        drills.append(wf.get("drill") or "Retry-path drill")
    for pf in out["partial_fixes"]:
        improvements.append({"point": f"**{pf['label']}.**", "why": pf["description"],
                             "drill": pf.get("drill") or ""})
        if pf_draw.get(pf["id"]):
            draw.append(pf_draw[pf["id"]])
        drills.append(pf.get("drill") or "Boundary drill")
    if not sg["hypothesis_before_edit"]:
        improvements.append({"point": "**Say the diagnosis before the fix.**",
                             "why": "You edited before stating what you expected and why. Interviewers grade the reasoning, not just the patch.",
                             "drill": "Before every edit, say: 'I expect X because Y; this test will show it.'"})
    if not sg["invariant_stated"]:
        improvements.append({"point": "**State the invariant.**",
                             "why": "e.g., " + m.get("invariant_example", "'after this call returns, the state satisfies every business rule.'"),
                             "drill": "Write the invariant as a comment before you change the loop."})
    if sg["tested_after_edit_ratio"] < 0.5 and sg["edit_bursts"]:
        improvements.append({"point": "**Run tests after every change.**",
                             "why": f"Only {int(sg['tested_after_edit_ratio'] * 100)}% of your edit bursts were followed by a test run within 2 minutes.",
                             "drill": "Edit, run, narrate the result. Every time."})
    if tests["own_tests_added"] <= 0:
        improvements.append({"point": "**Verify beyond the visible test.**",
                             "why": "You didn't add a test. The hidden tests check boundaries and denied / error paths.",
                             "drill": "Always add: one boundary test and one denied / error-path test."})
        draw.append(m.get("verification_draw") or {"title": "State before/after table",
                     "sketch": "Columns: call | input | state before | decision | state after. Fill a row for every call, including denied and error ones."})
    if sg["narrations_per_10min"] < 3:
        improvements.append({"point": "**Think out loud more.**",
                             "why": f"{sg['narrations_per_10min']} narrations per 10 minutes; longest silence {sg['longest_silence_min']} min.",
                             "drill": "When unsure, say 'I expect X, let me confirm.'"})
    if review is None:
        improvements.append({"point": "**Submit a review of the AI-suggested feature.**",
                             "why": "Every PANW format includes an AI-code review. It is 20% of the score.", "drill": "Code Review Drill: 3 reps."})
        drills.append("Code Review Drill (3 reps)")
    elif review["missed"]:
        top = review["missed"][:3]
        improvements.append({"point": f"**Missed in review:** {', '.join(m['gt_id'] for m in top)}.",
                             "why": "Each one is a real production risk.",
                             "drill": "For each, write the test: " + " | ".join(m["test_idea"] for m in top)})
        if len(draw) < 3:
            draw.append({"title": "Untrusted-input map",
                         "sketch": "Box the handler. Draw an arrow for every value read from the request (headers, args, body). "
                                   "Mark each arrow's sink: SQL, logs, limiter key, dict. Every arrow into a sink is a finding to test."})
        drills.append("Code Review Drill focused on: " + ", ".join(m["gt_id"] for m in top))
    for t in traps:
        if t["status"] == "missed":
            improvements.append({"point": f"**Accepted a flawed AI suggestion ({t['kind'].replace('_', ' ')}).**",
                                 "why": t["flaw"], "drill": t.get("how_to_catch", "")})
    if s.ai_mode != "off" and sg["ai_prompts"] and not any(f["tagged_problem"] for f in sg["prompt_features"]):
        improvements.append({"point": "**Tag the problem statement.**",
                             "why": "Untagged prompts give the assistant less context. HackerRank's own tip is to tag it.",
                             "drill": "Prompt Lab: rewrite a vague prompt as a spec (context, constraint, goal)."})
    drills = list(dict.fromkeys(drills + [f"Full session: {s.scenario_id} (AI ON)" if s.ai_mode == "off" else f"Full session: {s.scenario_id} (AI OFF)",
                                          "Behavioral: one STAR story out loud in 2 minutes"]))[:3]
    return {"strengths": strengths, "improvements": improvements, "draw_this": draw[:3], "next_drills": drills}


# ---------------------------------------------------------------------------- LLM grader
class Ev(BaseModel):
    event_id: str
    note: str = ""


class Imp(BaseModel):
    point: str
    why: str = ""
    drill: str = ""


class Draw(BaseModel):
    title: str
    sketch: str


class GraderOut(BaseModel):
    scores: dict[str, int]
    evidence: dict[str, list[Ev]] = Field(default_factory=dict)
    traps: list[dict] = Field(default_factory=list)
    review_findings: dict[str, list] = Field(default_factory=dict)
    strengths: list[str] = Field(default_factory=list)
    improvements: list[Imp] = Field(default_factory=list)
    draw_this: list[Draw] = Field(default_factory=list)
    overall_summary: str = ""


def llm_grade(db: DB, s: Session, payload: dict, competencies: list[str]) -> GraderOut | None:
    if not core.llm_on(s):
        return None
    system = render((PROMPTS / "grader.md").read_text(), competencies=", ".join(competencies))
    meter: dict = {}
    try:
        out = llm.complete_json(settings.grader_model, system,
                                [{"role": "user", "content": json.dumps(payload, default=str)[:150000]}],
                                GraderOut, max_tokens=12000, effort="medium", meter=meter)
    except llm.LLMUnavailable as e:
        log.warning("grader unavailable: %s", e)
        return None
    finally:
        core.add_cost(db, s, meter)
    return out


# ---------------------------------------------------------------------------- main entry
def build_report(db: DB, s: Session) -> dict[str, Any]:
    sc = loader.load(s.scenario_id)
    tests = run_final_tests(db, s)
    final_files = core.files(db, s.id)
    out = detect_outcomes(sc, tests, final_files)
    evs = core.events(db, s.id)
    sg = sig.compute(evs, s.started_at, s.ended_at or time.time(), s.ai_mode)
    rs = db.exec(select(ReviewSubmission).where(ReviewSubmission.session_id == s.id).order_by(ReviewSubmission.id)).all()
    review = None
    if rs:
        last = rs[-1]
        review = sig.match_review(json.loads(last.findings_json), sc.review_ground_truth())
        rev_ev = next((e for e in reversed(evs) if e.type == "review_submitted"), None)
        review["event_id"] = rev_ev.id if rev_ev else None
        review["findings"] = json.loads(last.findings_json)
        review["overall"] = last.overall_text
    traps = evaluate_traps(db, s, final_files)
    dup = sig.duplicated_loops(final_files)
    scores, evidence = deterministic_scores(s, sg, out, tests, review, traps, dup)
    competencies = list(scores)
    coach = coaching(s, sg, out, tests, review, traps)
    insufficient: list[str] = []
    summary = ""
    grader_used = False

    g = llm_grade(db, s, {
        "ground_truth": {k: sc.manifest.get(k) for k in ("bugs", "trap_wrong_fixes", "partial_fixes", "ai_traps")},
        "review_ground_truth": sc.review_ground_truth(),
        "signals": sg, "outcomes": out, "duplicated_loops": dup,
        "hidden_tests": {"passed": tests["hidden"]["passed"], "failed": tests["hidden"]["failed"]},
        "visible_tests": {"passed": tests["visible"]["passed"], "failed": tests["visible"]["failed"]},
        "own_tests_added": tests["own_tests_added"], "own_tests_expose_bugs": tests["own_tests_expose_bugs"],
        "traps": traps, "review": review, "deterministic_scores": scores,
        "interviewer_notes": s.state().get("notes_for_grader", []),
        "final_code": {p: c for p, c in final_files.items() if p.endswith(".py")},
        "events": [{"id": e.id, "t_min": round((e.ts - s.started_at) / 60, 1), "type": e.type,
                    "payload": json.dumps(e.payload())[:400]} for e in evs][-400:],
    }, competencies)
    if g:
        grader_used = True
        valid_ids = {str(e.id) for e in evs}
        for k in competencies:
            if k not in g.scores:
                continue
            cited = [x for x in g.evidence.get(k, []) if x.event_id.lstrip("#") in valid_ids]
            if cited:
                scores[k] = clamp(g.scores[k])
                evidence[k] = [{"event_id": x.event_id.lstrip("#"), "note": x.note} for x in cited]
            else:
                insufficient.append(k)
        if g.strengths:
            coach["strengths"] = g.strengths
        if g.improvements:
            coach["improvements"] = [i.model_dump() for i in g.improvements]
        if g.draw_this:
            coach["draw_this"] = [d.model_dump() for d in g.draw_this][:3]
        summary = g.overall_summary

    w = weights_for(sc, s)
    total = weighted_total(scores, w)
    if not summary:
        summary = (f"Weighted score {total}/100. Visible tests {'all pass' if out['visible_all_pass'] else 'not all passing'}; "
                   f"hidden {len(tests['hidden']['passed'])}/{len(tests['hidden']['passed']) + len(tests['hidden']['failed'])}.")
    report = {
        "session_id": s.id, "scenario": sc.public(), "ai_mode": s.ai_mode, "grader": "llm" if grader_used else "deterministic",
        "scores": scores, "weights": w, "weighted_total": total, "evidence": evidence,
        "insufficient_evidence": insufficient, "signals": sg, "outcomes": out,
        "tests": {"visible": _slim(tests["visible"]), "hidden": _slim(tests["hidden"]),
                  "own_tests_added": tests["own_tests_added"], "own_tests_expose_bugs": tests["own_tests_expose_bugs"]},
        "traps": traps, "review": review, "review_ground_truth": sc.review_ground_truth(),
        "review_artifact": sc.review_artifact(),
        "hints_used": s.hints_used, "time_used_min": round(core.elapsed_min(s), 1), "cost_usd": round(s.cost_usd, 4),
        "summary": summary, **coach,
        "files": {"start": core.start_files(db, s.id), "final": final_files, "reference": sc.reference_files()},
        "hidden_test_source": sc.hidden_test_files(),
        "timeline": _timeline(s, evs),
        "transcript": [{"id": m.id, "ts": m.ts, "t_min": round((m.ts - s.started_at) / 60, 1), "channel": m.channel,
                        "role": m.role, "content": m.content} for m in core.messages(db, s.id)],
        "duplicated_loops": dup,
    }
    return report


def _slim(r: dict) -> dict:
    return {"passed": r["passed"], "failed": r["failed"], "results": r["results"], "stdout": r["stdout"][-8000:]}


def _timeline(s: Session, evs) -> list[dict]:
    keep = {"phase_changed", "file_edited", "tests_run", "ai_prompt", "trap_delivered", "narration", "hint_given",
            "review_submitted", "submit_for_review", "chat_user", "ai_snippet_inserted", "review_interrupt"}
    out = []
    for e in evs:
        if e.type not in keep:
            continue
        p = e.payload()
        label = {"tests_run": f"tests: {len(p.get('passed', []))} pass / {len(p.get('failed', []))} fail",
                 "phase_changed": f"phase: {p.get('phase')}", "file_edited": f"edit {p.get('path', '')}",
                 "narration": (p.get("text") or "")[:80], "chat_user": (p.get("text") or "")[:80],
                 "ai_prompt": (p.get("text") or "")[:80], "trap_delivered": f"trap delivered: {p.get('trap_id')}",
                 "hint_given": f"hint L{p.get('level')}"}.get(e.type, e.type)
        out.append({"id": e.id, "t_min": round((e.ts - s.started_at) / 60, 2), "type": e.type, "label": label,
                    "message_id": p.get("message_id")})
    return out


def grade_async(session_id: str) -> None:
    def work():
        with DB(engine) as db:
            s = db.get(Session, session_id)
            try:
                rep = build_report(db, s)
                db.add(Score(session_id=s.id, scores_json=dumps(rep["scores"]), report_json=dumps(rep),
                             weighted_total=rep["weighted_total"]))
                s.status = "graded"
                db.add(s)
                db.commit()
                core.log_event(db, s.id, "session_graded", {"total": rep["weighted_total"]})
            except Exception as e:
                log.exception("grading failed")
                st = s.state()
                st["grading_error"] = str(e)[:500]
                s.set_state(st)
                s.status = "grading_failed"
                db.add(s)
                db.commit()

    threading.Thread(target=work, daemon=True).start()
