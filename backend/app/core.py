"""Shared session helpers: events, files, time and phase bookkeeping."""
from __future__ import annotations

import time
from typing import Any

from fastapi import HTTPException
from sqlmodel import Session as DB
from sqlmodel import select

import difflib

from app.models import Event, FileSnapshot, Message, Session, SessionFile, dumps
from app.scenarios import loader
from app.settings import settings


def get_session(db: DB, sid: str) -> Session:
    s = db.get(Session, sid)
    if not s:
        raise HTTPException(404, "session not found")
    return s


def log_event(db: DB, sid: str, type_: str, payload: dict[str, Any] | None = None, commit: bool = True) -> Event:
    ev = Event(session_id=sid, type=type_, payload_json=dumps(payload or {}))
    db.add(ev)
    if commit:
        db.commit()
        db.refresh(ev)
    return ev


def add_message(db: DB, sid: str, channel: str, role: str, content: str, meta: dict | None = None) -> Message:
    m = Message(session_id=sid, channel=channel, role=role, content=content, meta_json=dumps(meta or {}))
    db.add(m)
    db.commit()
    db.refresh(m)
    return m


def events(db: DB, sid: str) -> list[Event]:
    return list(db.exec(select(Event).where(Event.session_id == sid).order_by(Event.id)))


def messages(db: DB, sid: str, channel: str | None = None) -> list[Message]:
    q = select(Message).where(Message.session_id == sid)
    if channel:
        q = q.where(Message.channel == channel)
    return list(db.exec(q.order_by(Message.id)))


def files(db: DB, sid: str) -> dict[str, str]:
    return {f.path: f.content for f in db.exec(select(SessionFile).where(SessionFile.session_id == sid))}


def file_rows(db: DB, sid: str) -> list[SessionFile]:
    return list(db.exec(select(SessionFile).where(SessionFile.session_id == sid).order_by(SessionFile.path)))


def start_files(db: DB, sid: str) -> dict[str, str]:
    q = select(FileSnapshot).where(FileSnapshot.session_id == sid, FileSnapshot.kind == "start")
    return {f.path: f.content for f in db.exec(q)}


def elapsed_min(s: Session) -> float:
    end = s.ended_at or time.time()
    return max(0.0, (end - s.started_at) / 60.0)


def remaining_sec(s: Session) -> float:
    return max(0.0, s.duration_min * 60 - (time.time() - s.started_at))


def scaled_phases(s: Session) -> list[dict[str, Any]]:
    sc = loader.load(s.scenario_id)
    total = sc.manifest.get("est_minutes", 60) or 60
    k = s.duration_min / total
    out = []
    for p in sc.phases:
        a, b = p["target_minutes"]
        out.append({**p, "start_min": a * k, "end_min": b * k})
    return out


def time_phase_index(s: Session) -> int:
    em = elapsed_min(s)
    idx = 0
    for i, p in enumerate(scaled_phases(s)):
        if em >= p["start_min"]:
            idx = i
    return idx


def llm_on(s: Session) -> bool:
    return settings.llm_enabled and not s.llm_disabled


def add_cost(db: DB, s: Session, meter: dict) -> None:
    usd = meter.get("usd", 0.0)
    if not usd:
        return
    s.cost_usd += usd
    if s.cost_usd >= settings.max_session_usd:
        s.llm_disabled = True
        log_event(db, s.id, "cost_guard_tripped", {"usd": round(s.cost_usd, 4)}, commit=False)
    db.add(s)
    db.commit()


def write_file(db: DB, sid: str, path: str, content: str, kind: str = "autosave", source: str = "user") -> bool:
    """Save a session file, snapshot it, and log a file_edited event. Returns False if unchanged."""
    row = db.exec(select(SessionFile).where(SessionFile.session_id == sid, SessionFile.path == path)).first()
    if row and row.readonly:
        raise HTTPException(403, "file is read-only")
    old = row.content if row else ""
    if row and old == content:
        return False
    if row:
        row.content = content
        db.add(row)
    else:
        db.add(SessionFile(session_id=sid, path=path, content=content))
    db.add(FileSnapshot(session_id=sid, path=path, content=content, kind=kind))
    db.commit()
    diff = list(difflib.unified_diff(old.splitlines(), content.splitlines(), lineterm="", n=0))
    added = [d[1:] for d in diff if d.startswith("+") and not d.startswith("+++")]
    removed = [d[1:] for d in diff if d.startswith("-") and not d.startswith("---")]
    summary = f"+{len(added)}/-{len(removed)} lines"
    if added:
        summary += "; e.g. " + " | ".join(a.strip() for a in added[:3])[:200]
    log_event(db, sid, "file_edited", {"path": path, "summary": summary, "created": row is None,
                                       "added": len(added), "removed": len(removed), "source": source})
    return True
