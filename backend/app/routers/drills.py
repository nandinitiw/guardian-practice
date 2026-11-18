import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session as DB
from sqlmodel import select

from app import drills
from app.db import get_db
from app.models import DrillAttempt, dumps
from app.schemas import Finding

router = APIRouter(prefix="/api/drills", tags=["drills"])


@router.get("")
def list_items():
    return [drills.public(i) for i in drills.load_items()]


@router.get("/next")
def next_item(db: DB = Depends(get_db)):
    att = [(a.item_id, a.ts, a.result_json) for a in db.exec(select(DrillAttempt)).all()]
    return drills.public(drills.pick_next(att))


@router.get("/item/{item_id}")
def get_item(item_id: str):
    it = drills.item(item_id)
    if not it:
        raise HTTPException(404, "unknown item")
    return drills.public(it)


class Attempt(BaseModel):
    findings: list[Finding]
    seconds: int | None = None


@router.post("/{item_id}/attempt")
def attempt(item_id: str, req: Attempt, db: DB = Depends(get_db)):
    it = drills.item(item_id)
    if not it:
        raise HTTPException(404, "unknown item")
    findings = [f.model_dump() for f in req.findings if f.issue.strip() or f.test.strip()]
    res = drills.grade(it, findings)
    res["seconds"] = req.seconds
    db.add(DrillAttempt(item_id=item_id, findings_json=dumps(findings), result_json=dumps(res)))
    db.commit()
    return res


@router.get("/stats")
def stats(db: DB = Depends(get_db)):
    per: dict[str, dict[str, int]] = {}
    rows = db.exec(select(DrillAttempt)).all()
    for a in rows:
        r = json.loads(a.result_json)
        for m in r.get("matched", []):
            c = per.setdefault(m["vuln_class"], {"hit": 0, "total": 0})
            c["hit"] += 1
            c["total"] += 1
        for m in r.get("missed", []):
            c = per.setdefault(m["vuln_class"], {"hit": 0, "total": 0})
            c["total"] += 1
    return {"attempts": len(rows), "vuln_classes": per}
