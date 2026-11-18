"""Behavioral practice: question bank, story bank (user-authored only), feedback."""
from __future__ import annotations

import json
import random
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session as DB
from sqlmodel import select

from app.db import get_db
from app.llm import client as llm
from app.llm.interviewer import BEHAVIORAL
from app.models import BehavioralAttempt, Story, dumps
from app.settings import settings

router = APIRouter(prefix="/api", tags=["behavioral"])
QS = {q["id"]: q for q in BEHAVIORAL["questions"]}
THEMES = sorted({q["theme"] for q in BEHAVIORAL["questions"]})


@router.get("/behavioral/questions")
def questions():
    return {"themes": THEMES, "questions": BEHAVIORAL["questions"]}


@router.get("/behavioral/question")
def question(theme: str | None = None, db: DB = Depends(get_db)):
    pool = [q for q in BEHAVIORAL["questions"] if not theme or q["theme"] == theme] or BEHAVIORAL["questions"]
    recent = {a.question_id for a in db.exec(select(BehavioralAttempt).order_by(BehavioralAttempt.ts.desc())).all()[:10]}
    fresh = [q for q in pool if q["id"] not in recent] or pool
    q = random.choice(fresh)
    return {**q, "suggested_stories": suggest(db, q["theme"])}


def suggest(db: DB, theme: str) -> list[dict]:
    out = []
    for s in db.exec(select(Story)).all():
        themes = [t.strip() for t in s.themes.split(",") if t.strip()]
        if theme in themes:
            out.append({"id": s.id, "title": s.title})
    return out


class StoryIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    themes: list[str] = Field(default_factory=list)
    situation: str = ""
    action: str = ""
    result: str = ""
    reflection: str = ""


def story_out(s: Story) -> dict:
    return {"id": s.id, "title": s.title, "themes": [t for t in s.themes.split(",") if t], "situation": s.situation,
            "action": s.action, "result": s.result, "reflection": s.reflection}


@router.get("/stories")
def list_stories(db: DB = Depends(get_db)):
    return [story_out(s) for s in db.exec(select(Story).order_by(Story.id)).all()]


@router.post("/stories")
def create_story(req: StoryIn, db: DB = Depends(get_db)):
    s = Story(title=req.title, themes=",".join(req.themes), situation=req.situation, action=req.action,
              result=req.result, reflection=req.reflection)
    db.add(s)
    db.commit()
    db.refresh(s)
    return story_out(s)


@router.put("/stories/{sid}")
def update_story(sid: int, req: StoryIn, db: DB = Depends(get_db)):
    s = db.get(Story, sid)
    if not s:
        raise HTTPException(404, "no story")
    s.title, s.themes, s.situation, s.action, s.result, s.reflection = (
        req.title, ",".join(req.themes), req.situation, req.action, req.result, req.reflection)
    db.add(s)
    db.commit()
    return story_out(s)


@router.delete("/stories/{sid}")
def delete_story(sid: int, db: DB = Depends(get_db)):
    s = db.get(Story, sid)
    if s:
        db.delete(s)
        db.commit()
    return {"deleted": True}


class AttemptIn(BaseModel):
    question_id: str
    answer: str = Field(..., min_length=1, max_length=10000)
    story_id: int | None = None


class Feedback(BaseModel):
    scores: dict[str, int]
    strengths: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    overclaim_flags: list[str] = Field(default_factory=list)
    tighter_version: str = ""


OVERCLAIM = re.compile(r"\b(single[- ]handedly|by myself|on my own|i alone|all by myself|i (?:built|wrote|designed|created|ran|led) (?:the )?(?:whole|entire)|i was (?:solely|the only one)|solely responsible|without any help)\b", re.IGNORECASE)


def deterministic_feedback(q: dict, answer: str) -> dict:
    words = re.findall(r"\b\w[\w'-]*\b", answer)
    n = len(words)
    i_count = len(re.findall(r"\b(I|I'm|I've|I'd|my|me)\b", answer))
    we_count = len(re.findall(r"\b(we|our|us|team)\b", answer, re.IGNORECASE))
    has_num = bool(re.search(r"\d|percent|\bhalf\b|\btwice\b|\bdoubled\b", answer, re.IGNORECASE))
    has_result = bool(re.search(r"\b(result|outcome|so that|in the end|ended up|reduced|increased|improved|saved|cut|shipped|launched|fixed)\b", answer, re.IGNORECASE))
    has_situation = bool(re.search(r"\b(when|at|during|while|last (?:year|summer|semester))\b", answer, re.IGNORECASE))
    has_reflect = bool(re.search(r"\b(learned|next time|differently|would have|takeaway)\b", answer, re.IGNORECASE))
    flags = [f"\"{m.group(0)}\": check this is accurate; on a 3-5 person team, say what YOU did and credit the team." for m in OVERCLAIM.finditer(answer)]
    if we_count and flags:
        flags.append("You mention the team and also claim sole ownership. Pick precise wording.")
    sc = {
        "structure": 1 + has_situation + (i_count > 0) + has_result,
        "specificity": 1 + has_num + (i_count >= 3) + (i_count >= we_count),
        "honesty": 4 - min(3, len(flags)),
        "relevance": 3,
        "concision": 4 if 90 <= n <= 260 else 3 if 60 <= n <= 350 else 2 if n >= 30 else 1,
    }
    strengths, imps = [], []
    if has_num:
        strengths.append("**Concrete number.** You quantified the outcome.")
    if i_count >= we_count and i_count >= 3:
        strengths.append("**Clear ownership.** Your own actions come through.")
    if has_reflect:
        strengths.append("**Reflection.** You said what you learned.")
    if not has_situation:
        imps.append("**Open with the situation** in one sentence: where, when, what was at stake.")
    if not has_result:
        imps.append("**End with the result.** What changed because of what you did?")
    if not has_num:
        imps.append("**Add one number**: time saved, users affected, bugs fixed, days to ship.")
    if we_count > i_count:
        imps.append("**More \"I\", less \"we\".** Interviewers grade your actions; credit the team once, then say what you did.")
    if n > 300:
        imps.append(f"**Too long** ({n} words). Aim for about 150-250 words (90 seconds).")
    if n < 60:
        imps.append(f"**Too short** ({n} words). Add the action steps you took.")
    if not has_reflect:
        imps.append("**Close with a takeaway**: what you'd do differently next time.")
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", answer.strip()) if s.strip()]
    pick = []
    if sents:
        pick.append(sents[0])
        act = next((s for s in sents[1:] if re.search(r"\bI\b", s)), None)
        if act:
            pick.append(act)
        res = next((s for s in reversed(sents) if re.search(r"\d|result|so |reduced|improved|fixed|shipped", s, re.IGNORECASE)), sents[-1])
        if res not in pick:
            pick.append(res)
    return {"scores": {k: max(1, min(4, v)) for k, v in sc.items()}, "strengths": strengths, "improvements": imps,
            "overclaim_flags": flags, "tighter_version": " ".join(pick),
            "stats": {"words": n, "i_count": i_count, "we_count": we_count}, "source": "deterministic"}


@router.post("/behavioral/attempt")
def attempt(req: AttemptIn, db: DB = Depends(get_db)):
    q = QS.get(req.question_id)
    if not q:
        raise HTTPException(404, "unknown question")
    fb = deterministic_feedback(q, req.answer)
    if settings.llm_enabled:
        try:
            from pathlib import Path

            system = (Path(__file__).resolve().parent.parent / "llm" / "prompts" / "behavioral.md").read_text()
            out = llm.complete_json(settings.interviewer_model, system,
                                    [{"role": "user", "content": f"Question: {q['text']}\n\nHer answer:\n{req.answer}"}],
                                    Feedback, max_tokens=3000, effort="low")
            fb = {**out.model_dump(), "stats": fb["stats"], "source": "llm",
                  "overclaim_flags": list(dict.fromkeys(out.overclaim_flags + fb["overclaim_flags"]))}
        except llm.LLMUnavailable:
            pass
    db.add(BehavioralAttempt(question_id=req.question_id, story_id=req.story_id, answer=req.answer,
                             feedback_json=dumps(fb)))
    db.commit()
    return fb


@router.get("/behavioral/attempts")
def attempts(db: DB = Depends(get_db)):
    rows = db.exec(select(BehavioralAttempt).order_by(BehavioralAttempt.ts.desc())).all()[:50]
    return [{"id": a.id, "ts": a.ts, "question": QS.get(a.question_id, {}).get("text"), "answer": a.answer,
             "feedback": json.loads(a.feedback_json)} for a in rows]
