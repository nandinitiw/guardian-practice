import logging

from fastapi import FastAPI

from app.db import init_db
from app.routers import assistant, scenarios, sessions, stats


class JsonFormatter(logging.Formatter):
    def format(self, record):
        import json

        return json.dumps({"level": record.levelname, "logger": record.name, "msg": record.getMessage()})


h = logging.StreamHandler()
h.setFormatter(JsonFormatter())
logging.getLogger("guardian").addHandler(h)
logging.getLogger("guardian").setLevel(logging.INFO)

from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(_app):
    init_db()
    _resume_grading()
    yield


def _resume_grading():
    """A restart can kill an in-flight grading thread; pick those sessions back up."""
    from sqlmodel import Session as DB
    from sqlmodel import select

    from app.db import engine
    from app.models import Session
    from app.scoring.report import grade_async

    with DB(engine) as db:
        for s in db.exec(select(Session).where(Session.status == "submitted")).all():
            grade_async(s.id)


app = FastAPI(title="Guardian Practice", version="0.1.0", lifespan=lifespan)
app.include_router(scenarios.router)
app.include_router(sessions.router)
app.include_router(assistant.router)
app.include_router(stats.router)

try:
    from app.routers import behavioral, drills

    app.include_router(drills.router)
    app.include_router(behavioral.router)
except ImportError:  # phase 3 modules optional
    pass


@app.get("/api/health")
def health():
    from app.settings import settings

    return {"ok": True, "llm_enabled": settings.llm_enabled}
