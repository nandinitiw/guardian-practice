"""Session lifecycle, files, runs, interviewer chat, review, submit, report."""
from __future__ import annotations

import json
import random
import time
from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import Session as DB
from sqlmodel import select

from app import core
from app.db import get_db
from app.llm import interviewer
from app.models import FileSnapshot, ReviewSubmission, Score, Session, SessionFile, TestRun, dumps
from app.sandbox.runner import run_file, run_pytest
from app.scenarios import loader
from app.schemas import ClientEvent, FileRename, FileSave, PadReq, ReviewReq, RunReq, SessionCreate, TextReq
from app.scoring import report as reporting
from app.settings import settings

router = APIRouter(prefix="/api/sessions", tags=["sessions"])

CLIENT_EVENTS = {"file_opened", "ai_snippet_inserted", "ai_completion_accepted", "review_finding_added",
                 "diff_viewed", "scratchpad_saved", "reference_viewed"}


def sse(gen: Iterator[dict]) -> StreamingResponse:
    def body():
        for item in gen:
            yield f"data: {json.dumps(item, default=str)}\n\n"
        yield "data: {\"done\": true}\n\n"
    return StreamingResponse(body(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def public_state(db: DB, s: Session, include_files: bool = True) -> dict:
    """Everything the candidate may see. NEVER include state_json, traps, or ground truth."""
    sc = loader.load(s.scenario_id)
    phases = core.scaled_phases(s)
    d = {
        "id": s.id, "scenario": sc.public(), "ai_mode": s.ai_mode, "question_type": s.question_type,
        "trap_policy": s.trap_policy, "strictness": s.strictness, "duration_min": s.duration_min,
        "started_at": s.started_at, "ended_at": s.ended_at, "status": s.status,
        "phase": s.phase or "warmup", "phase_index": s.phase_index,
        "phases": [{"id": p["id"], "title": p["title"], "start_min": round(p["start_min"], 2),
                    "end_min": round(p["end_min"], 2)} for p in phases],
        "remaining_sec": core.remaining_sec(s), "server_time": time.time(),
        "hint_budget": s.hint_budget, "hints_used": s.hints_used,
        "review_unlocked": s.review_unlocked, "notes": s.notes, "scratchpad": s.scratchpad,
        "llm_enabled": core.llm_on(s), "cost_usd": round(s.cost_usd, 4), "max_session_usd": settings.max_session_usd,
        "assistant_modes": __import__("app.llm.assistant", fromlist=["allowed_modes"]).allowed_modes(s),
        "assistant_models": settings.assistant_model_choices.split(",") if s.ai_mode == "unguarded" else [],
        "messages": [{"id": m.id, "ts": m.ts, "channel": m.channel, "role": m.role, "content": m.content}
                     for m in core.messages(db, s.id)],
    }
    if include_files:
        d["files"] = [{"path": f.path, "content": f.content, "readonly": f.readonly} for f in core.file_rows(db, s.id)]
        d["start_files"] = core.start_files(db, s.id)
    return d


@router.post("")
def create_session(req: SessionCreate, db: DB = Depends(get_db)):
    try:
        sc = loader.load(req.scenario_id)
    except KeyError:
        raise HTTPException(404, "unknown scenario")
    seed = req.seed if req.seed is not None else random.randint(1, 10**6)
    s = Session(scenario_id=sc.id, ai_mode=req.ai_mode, question_type=req.question_type,
                trap_policy=req.trap_policy, trap_seed=seed, strictness=req.strictness,
                duration_min=req.duration_min, hint_budget=req.hint_budget)
    db.add(s)
    db.commit()
    db.refresh(s)
    for path, content in sc.repo_files().items():
        ro = path in sc.readonly
        db.add(SessionFile(session_id=s.id, path=path, content=content, readonly=ro))
        db.add(FileSnapshot(session_id=s.id, path=path, content=content, kind="start"))
    db.commit()
    core.log_event(db, s.id, "session_started", {"ai_mode": s.ai_mode, "question_type": s.question_type,
                                                 "trap_policy": s.trap_policy, "seed": seed})
    interviewer.start(db, s)
    return public_state(db, s)


@router.get("")
def list_sessions(db: DB = Depends(get_db)):
    rows = db.exec(select(Session).order_by(Session.started_at.desc())).all()
    out = []
    for s in rows[:100]:
        sc_row = db.exec(select(Score).where(Score.session_id == s.id).order_by(Score.id.desc())).first()
        out.append({"id": s.id, "scenario_id": s.scenario_id, "ai_mode": s.ai_mode, "status": s.status,
                    "started_at": s.started_at, "duration_min": s.duration_min,
                    "weighted_total": sc_row.weighted_total if sc_row else None,
                    "scores": json.loads(sc_row.scores_json) if sc_row else None})
    return out


@router.get("/{sid}")
def get_session_state(sid: str, db: DB = Depends(get_db)):
    return public_state(db, core.get_session(db, sid))


@router.post("/{sid}/tick")
def tick(sid: str, db: DB = Depends(get_db)):
    s = core.get_session(db, sid)
    msgs = interviewer.tick(db, s)
    return {"messages": msgs, "phase": s.phase or "warmup", "phase_index": s.phase_index,
            "remaining_sec": core.remaining_sec(s), "review_unlocked": s.review_unlocked, "status": s.status}


def _require_active(s: Session):
    if s.status != "active":
        raise HTTPException(409, "session is locked (submitted)")


@router.post("/{sid}/files")
def save_file(sid: str, req: FileSave, db: DB = Depends(get_db)):
    s = core.get_session(db, sid)
    _require_active(s)
    path = req.path.strip().lstrip("/")
    if not path or ".." in path.split("/"):
        raise HTTPException(400, "bad path")
    changed = core.write_file(db, sid, path, req.content, kind=req.kind)
    if not changed:
        return {"saved": True, "changed": False}
    return {"saved": True, "changed": True}


@router.delete("/{sid}/files")
def delete_file(sid: str, path: str, db: DB = Depends(get_db)):
    s = core.get_session(db, sid)
    _require_active(s)
    row = db.exec(select(SessionFile).where(SessionFile.session_id == sid, SessionFile.path == path)).first()
    if not row:
        raise HTTPException(404, "no such file")
    if row.readonly:
        raise HTTPException(403, "file is read-only")
    db.delete(row)
    db.commit()
    core.log_event(db, sid, "file_edited", {"path": path, "deleted": True, "summary": "deleted"})
    return {"deleted": True}


@router.post("/{sid}/files/rename")
def rename_file(sid: str, req: FileRename, db: DB = Depends(get_db)):
    s = core.get_session(db, sid)
    _require_active(s)
    row = db.exec(select(SessionFile).where(SessionFile.session_id == sid, SessionFile.path == req.path)).first()
    if not row or row.readonly:
        raise HTTPException(400, "cannot rename")
    new = req.new_path.strip().lstrip("/")
    if not new or ".." in new.split("/"):
        raise HTTPException(400, "bad path")
    row.path = new
    db.add(row)
    db.commit()
    core.log_event(db, sid, "file_edited", {"path": new, "renamed_from": req.path, "summary": "renamed"})
    return {"renamed": True}


@router.post("/{sid}/run")
def run(sid: str, req: RunReq, db: DB = Depends(get_db)):
    s = core.get_session(db, sid)
    fs = core.files(db, sid)
    if req.kind == "tests":
        res = run_pytest(fs, ["tests"])
        db.add(TestRun(session_id=sid, kind="visible", results_json=dumps(res), stdout=res["stdout"]))
        db.commit()
        core.log_event(db, sid, "tests_run", {"passed": res["passed"], "failed": res["failed"],
                                              "collection_error": res["collection_error"]})
        return res
    if not req.path or req.path not in fs:
        raise HTTPException(400, "pick a file to run")
    res = run_file(fs, req.path)
    db.add(TestRun(session_id=sid, kind="file", results_json=dumps(res), stdout=res["stdout"] + res["stderr"]))
    db.commit()
    core.log_event(db, sid, "run_file", {"path": req.path, "exit_code": res["exit_code"],
                                         "stdout": res["stdout"][:500], "stderr": res["stderr"][:500]})
    return res


@router.post("/{sid}/narrate")
def narrate(sid: str, req: TextReq, db: DB = Depends(get_db)):
    s = core.get_session(db, sid)
    reply = interviewer.narrate(db, s, req.text)
    return {"reply": reply}


@router.post("/{sid}/chat")
def chat(sid: str, req: TextReq, db: DB = Depends(get_db)):
    s = core.get_session(db, sid)
    return sse(interviewer.respond(db, s, req.text))


@router.post("/{sid}/hint")
def hint(sid: str, db: DB = Depends(get_db)):
    s = core.get_session(db, sid)
    _require_active(s)
    msg = interviewer.hint(db, s)
    return {"message": msg, "hints_used": s.hints_used, "hint_budget": s.hint_budget}


@router.post("/{sid}/events")
def client_event(sid: str, req: ClientEvent, db: DB = Depends(get_db)):
    core.get_session(db, sid)
    if req.type not in CLIENT_EVENTS:
        raise HTTPException(400, "unknown event type")
    ev = core.log_event(db, sid, req.type, {k: (v[:4000] if isinstance(v, str) else v) for k, v in req.payload.items()})
    return {"id": ev.id}


@router.post("/{sid}/pads")
def save_pads(sid: str, req: PadReq, db: DB = Depends(get_db)):
    s = core.get_session(db, sid)
    if req.notes is not None:
        s.notes = req.notes
    if req.scratchpad is not None:
        if req.scratchpad != s.scratchpad:
            core.log_event(db, sid, "scratchpad_saved", {"text": req.scratchpad[:4000]}, commit=False)
        s.scratchpad = req.scratchpad
    db.add(s)
    db.commit()
    return {"saved": True}


@router.post("/{sid}/review/start")
def review_start(sid: str, db: DB = Depends(get_db)):
    """Candidate finished early: interviewer jumps to the review interruption."""
    s = core.get_session(db, sid)
    _require_active(s)
    ids = loader.load(s.scenario_id).phase_ids()
    if "ai_review" in ids and not s.review_unlocked:
        msgs = interviewer.advance_phase(db, s, ids.index("ai_review"), "early")
    else:
        msgs = []
    return {"messages": msgs, "review_unlocked": s.review_unlocked}


@router.get("/{sid}/review_artifact")
def review_artifact(sid: str, db: DB = Depends(get_db)):
    s = core.get_session(db, sid)
    if not s.review_unlocked:
        raise HTTPException(403, "review not started yet")
    return {"artifact": loader.load(s.scenario_id).review_artifact(),
            "hypothetical": s.ai_mode == "off"}


@router.post("/{sid}/review")
def submit_review(sid: str, req: ReviewReq, db: DB = Depends(get_db)):
    s = core.get_session(db, sid)
    _require_active(s)
    if not s.review_unlocked:
        raise HTTPException(403, "review not started yet")
    findings = [f.model_dump() for f in req.findings if f.issue.strip() or f.test.strip()]
    db.add(ReviewSubmission(session_id=sid, findings_json=dumps(findings), overall_text=req.overall))
    db.commit()
    core.log_event(db, sid, "review_submitted", {"n_findings": len(findings), "final": req.final})
    return {"saved": True, "n_findings": len(findings)}


@router.post("/{sid}/submit")
def submit(sid: str, sync: bool = False, db: DB = Depends(get_db)):
    s = core.get_session(db, sid)
    if s.status != "active":
        return {"status": s.status}
    s.status = "submitted"
    s.ended_at = time.time()
    db.add(s)
    db.commit()
    for path, content in core.files(db, sid).items():
        db.add(FileSnapshot(session_id=sid, path=path, content=content, kind="submit"))
    db.commit()
    core.log_event(db, sid, "submit_for_review", {})
    core.log_event(db, sid, "session_ended", {"elapsed_min": round(core.elapsed_min(s), 1)})
    if sync:
        rep = reporting.build_report(db, s)
        db.add(Score(session_id=s.id, scores_json=dumps(rep["scores"]), report_json=dumps(rep),
                     weighted_total=rep["weighted_total"]))
        s.status = "graded"
        db.add(s)
        db.commit()
    else:
        reporting.grade_async(sid)
    return {"status": s.status}


@router.get("/{sid}/report")
def get_report(sid: str, db: DB = Depends(get_db)):
    s = core.get_session(db, sid)
    if s.status == "active":
        raise HTTPException(403, "report is locked until you submit")
    if s.status == "submitted":
        return {"status": "grading"}
    if s.status == "grading_failed":
        return {"status": "failed", "error": s.state().get("grading_error", "unknown error")}
    row = db.exec(select(Score).where(Score.session_id == sid).order_by(Score.id.desc())).first()
    return {"status": "ready", "report": json.loads(row.report_json)}


@router.post("/{sid}/regrade")
def regrade(sid: str, db: DB = Depends(get_db)):
    s = core.get_session(db, sid)
    if s.status == "active":
        raise HTTPException(409, "submit first")
    s.status = "submitted"
    db.add(s)
    db.commit()
    reporting.grade_async(sid)
    return {"status": "grading"}
