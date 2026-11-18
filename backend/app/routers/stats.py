"""Settings and progress stats."""
import json

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session as DB
from sqlmodel import select

from app.db import get_db
from app.models import DrillAttempt, Score, Session, SettingKV
from app.settings import settings

router = APIRouter(prefix="/api", tags=["stats"])

EDITABLE = {"onsite_date", "onsite_label", "theme"}
FOCUS_DEFAULT = [
    {"id": "diagnosis_first", "title": "Diagnosis before the fix", "practice": "State the diagnosis and the invariant first."},
    {"id": "hand_trace", "title": "Hand-trace slips", "practice": "Write the data structure before and after each line, including denied and error paths."},
    {"id": "verify_beyond_visible", "title": "Verifying only the visible test", "practice": "Always run the retry or denied path and a boundary."},
    {"id": "silent_when_unsure", "title": "Staying silent when unsure", "practice": "Say 'I expect X, let me confirm.'"},
]


def kv(db: DB) -> dict:
    return {r.key: r.value for r in db.exec(select(SettingKV))}


@router.get("/settings")
def get_settings(db: DB = Depends(get_db)):
    o = kv(db)
    return {
        "api_key_present": bool(settings.anthropic_api_key),
        "llm_enabled": settings.llm_enabled,
        "interviewer_model": settings.interviewer_model, "assistant_model": settings.assistant_model,
        "grader_model": settings.grader_model, "fast_model": settings.fast_model,
        "max_session_usd": settings.max_session_usd, "sandbox_timeout_sec": settings.sandbox_timeout_sec,
        "onsite_date": o.get("onsite_date", settings.onsite_date),
        "onsite_label": o.get("onsite_label", settings.onsite_label),
        "theme": o.get("theme", "dark"),
    }


class SettingsPut(BaseModel):
    onsite_date: str | None = None
    onsite_label: str | None = None
    theme: str | None = None


@router.put("/settings")
def put_settings(req: SettingsPut, db: DB = Depends(get_db)):
    for k, v in req.model_dump(exclude_none=True).items():
        if k in EDITABLE:
            row = db.get(SettingKV, k) or SettingKV(key=k)
            row.value = v
            db.add(row)
    db.commit()
    return get_settings(db)


@router.get("/stats")
def stats(db: DB = Depends(get_db)):
    scores = db.exec(select(Score).order_by(Score.ts)).all()
    trend = []
    weak: dict[str, list[int]] = {}
    for sc in scores:
        s = db.get(Session, sc.session_id)
        d = json.loads(sc.scores_json)
        trend.append({"session_id": sc.session_id, "ts": sc.ts, "ai_mode": s.ai_mode if s else None,
                      "total": sc.weighted_total, **d})
        for k, v in d.items():
            weak.setdefault(k, []).append(v)
    comp_avg = {k: round(sum(v[-3:]) / len(v[-3:]), 2) for k, v in weak.items()}
    vuln: dict[str, dict[str, int]] = {}
    for a in db.exec(select(DrillAttempt)).all():
        r = json.loads(a.result_json)
        for m in r.get("matched", []):
            c = vuln.setdefault(m.get("vuln_class", "?"), {"hit": 0, "total": 0})
            c["hit"] += 1
            c["total"] += 1
        for m in r.get("missed", []):
            c = vuln.setdefault(m.get("vuln_class", "?"), {"hit": 0, "total": 0})
            c["total"] += 1
    focus = list(FOCUS_DEFAULT)
    low = sorted(comp_avg.items(), key=lambda kv_: kv_[1])[:2]
    for k, v in low:
        if v < 3:
            focus.insert(0, {"id": f"comp_{k}", "title": f"Low recent score: {k.replace('_', ' ')}",
                             "practice": f"Average {v}/4 over your last sessions."})
    last = trend[-1] if trend else None
    streak = _streak([t["ts"] for t in trend] + [a.ts for a in db.exec(select(DrillAttempt)).all()])
    return {"trend": trend, "competency_avg": comp_avg, "vuln_classes": vuln, "focus_areas": focus[:6],
            "last_session": last, "streak_days": streak, "sessions": len(trend)}


def _streak(tss: list[float]) -> int:
    import datetime as dt

    days = {dt.date.fromtimestamp(t) for t in tss}
    d = dt.date.today()
    n = 0
    while d in days:
        n += 1
        d -= dt.timedelta(days=1)
    return n
