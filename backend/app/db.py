from __future__ import annotations

from sqlmodel import Session as DBSession
from sqlmodel import SQLModel, create_engine

from app.settings import settings

engine = create_engine(settings.database_url, connect_args={"check_same_thread": False})


def init_db() -> None:
    from app import models  # noqa: F401

    SQLModel.metadata.create_all(engine)


def get_db():
    with DBSession(engine) as s:
        yield s
