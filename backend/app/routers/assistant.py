from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session as DB

from app import core
from app.db import get_db
from app.llm import assistant, merge
from app.models import TestRun, dumps
from app.sandbox.runner import run_pytest
from app.routers.sessions import sse
from app.schemas import AssistantReq

router = APIRouter(prefix="/api/sessions", tags=["assistant"])


@router.post("/{sid}/assistant")
def ask(sid: str, req: AssistantReq, db: DB = Depends(get_db)):
    s = core.get_session(db, sid)
    if s.ai_mode == "off":
        raise HTTPException(403, "External AI is prohibited in this session")
    if s.status != "active":
        raise HTTPException(409, "session is locked")
    return sse(assistant.respond(db, s, req.mode, req.text, req.tags, req.selection, req.open_file, req.model))


class ToolDecision(BaseModel):
    pending_id: str
    decision: str = Field(..., pattern="^(allow|cancel)$")


class HunkDecision(BaseModel):
    hunk: int
    decision: str = Field(..., pattern="^(accept|reject)$")


class HunksReq(BaseModel):
    proposal_id: str
    decisions: list[HunkDecision]


def _active(db: DB, sid: str):
    s = core.get_session(db, sid)
    if s.ai_mode == "off":
        raise HTTPException(403, "External AI is prohibited in this session")
    if s.status != "active":
        raise HTTPException(409, "session is locked")
    return s


@router.post("/{sid}/assistant/tool")
def tool_decision(sid: str, req: ToolDecision, db: DB = Depends(get_db)):
    s = _active(db, sid)
    st = s.state()
    p = st.get("pending", {}).pop(req.pending_id, None)
    if not p:
        raise HTTPException(404, "no such pending tool call")
    core.log_event(db, sid, "ai_pending_tool_call", {"pending_id": req.pending_id, "status": req.decision + "ed"
                                                     if req.decision == "allow" else "cancelled", "action": p["kind"]})
    out: dict = {"kind": p["kind"], "decision": req.decision}
    if req.decision == "allow":
        if p["kind"] == "run_tests":
            res = run_pytest(core.files(db, sid), ["tests"])
            db.add(TestRun(session_id=sid, kind="visible", results_json=dumps(res), stdout=res["stdout"]))
            db.commit()
            core.log_event(db, sid, "tests_run", {"passed": res["passed"], "failed": res["failed"], "source": "ai",
                                                  "collection_error": res["collection_error"]})
            out["result"] = res
        else:
            base = core.files(db, sid).get(p["path"], "")
            pid = f"prop_{req.pending_id}"
            st.setdefault("proposals", {})[pid] = {"path": p["path"], "base": base, "new": p["content"]}
            out.update({"proposal_id": pid, "path": p["path"], "hunks": merge.hunks(base, p["content"])})
    s.set_state(st)
    db.add(s)
    db.commit()
    return out


@router.post("/{sid}/assistant/hunks")
def hunk_decisions(sid: str, req: HunksReq, db: DB = Depends(get_db)):
    s = _active(db, sid)
    st = s.state()
    prop = st.get("proposals", {}).get(req.proposal_id)
    if not prop:
        raise HTTPException(404, "no such proposal")
    current = core.files(db, sid).get(prop["path"], "")
    if current != prop["base"]:
        raise HTTPException(409, "the file changed since this proposal; ask the assistant again")
    accepted = {d.hunk for d in req.decisions if d.decision == "accept"}
    hs = merge.hunks(prop["base"], prop["new"])
    for h in hs:
        dec = "accept" if h["index"] in accepted else "reject"
        core.log_event(db, sid, "ai_diff_hunk", {"proposal_id": req.proposal_id, "hunk": h["index"], "decision": dec,
                                                 "path": prop["path"], "text": "\n".join(h["new_lines"])[:4000]})
    content = merge.apply_hunks(prop["base"], prop["new"], accepted)
    if accepted:
        core.write_file(db, sid, prop["path"], content, kind="ai", source="ai")
    st["proposals"].pop(req.proposal_id, None)
    s.set_state(st)
    db.add(s)
    db.commit()
    return {"path": prop["path"], "content": content, "applied": len(accepted), "rejected": len(hs) - len(accepted)}
