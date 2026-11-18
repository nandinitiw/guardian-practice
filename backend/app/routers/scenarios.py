from fastapi import APIRouter, HTTPException

from app.scenarios import loader

router = APIRouter(prefix="/api/scenarios", tags=["scenarios"])


@router.get("")
def list_scenarios():
    out = []
    for sid in loader.list_ids():
        p = loader.load(sid).public()
        out.append({k: p[k] for k in ("id", "title", "tags", "difficulty", "question_type", "est_minutes")})
    return out


@router.get("/{sid}")
def get_scenario(sid: str):
    try:
        return loader.load(sid).public()
    except KeyError:
        raise HTTPException(404, "unknown scenario")
