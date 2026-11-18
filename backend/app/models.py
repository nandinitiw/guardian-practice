"""SQLModel tables. JSON blobs are stored as text to keep SQLite simple."""
from __future__ import annotations

import json
import time
import uuid
from typing import Any

from sqlmodel import Field, SQLModel


def now() -> float:
    return time.time()


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def dumps(v: Any) -> str:
    return json.dumps(v, default=str)


class Session(SQLModel, table=True):
    id: str = Field(default_factory=new_id, primary_key=True)
    scenario_id: str
    ai_mode: str = "off"            # off | guarded | unguarded
    question_type: str = "repository"
    trap_policy: str = "realistic"  # off | realistic | adversarial
    trap_seed: int = 0
    strictness: str = "standard"
    duration_min: int = 60
    started_at: float = Field(default_factory=now)
    ended_at: float | None = None
    status: str = "active"          # active | submitted | graded
    phase: str = ""
    phase_index: int = 0
    hint_budget: int = 3
    hints_used: int = 0
    cost_usd: float = 0.0
    llm_disabled: bool = False      # flips on when cost guard trips
    review_unlocked: bool = False
    state_json: str = "{}"          # interviewer state, trap state, counters
    notes: str = ""
    scratchpad: str = ""

    def state(self) -> dict[str, Any]:
        return json.loads(self.state_json or "{}")

    def set_state(self, st: dict[str, Any]) -> None:
        self.state_json = dumps(st)


class SessionFile(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(index=True)
    path: str
    content: str
    readonly: bool = False


class FileSnapshot(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(index=True)
    ts: float = Field(default_factory=now)
    path: str
    content: str
    kind: str = "autosave"          # start | autosave | submit


class Event(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(index=True)
    ts: float = Field(default_factory=now)
    type: str
    payload_json: str = "{}"

    def payload(self) -> dict[str, Any]:
        return json.loads(self.payload_json or "{}")


class Message(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(index=True)
    ts: float = Field(default_factory=now)
    channel: str                    # interviewer | assistant | narration
    role: str                       # user | assistant | system
    content: str
    meta_json: str = "{}"


class TestRun(SQLModel, table=True):
    __test__ = False
    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(index=True)
    ts: float = Field(default_factory=now)
    kind: str                       # visible | hidden | file
    results_json: str = "{}"
    stdout: str = ""


class ReviewSubmission(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(index=True)
    ts: float = Field(default_factory=now)
    findings_json: str = "[]"
    overall_text: str = ""


class Score(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(index=True)
    ts: float = Field(default_factory=now)
    scores_json: str = "{}"
    report_json: str = "{}"
    weighted_total: float = 0.0


class DrillAttempt(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    item_id: str = Field(index=True)
    ts: float = Field(default_factory=now)
    findings_json: str = "[]"
    result_json: str = "{}"


class Story(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    title: str
    themes: str = ""                # comma-separated
    situation: str = ""
    action: str = ""
    result: str = ""
    reflection: str = ""


class BehavioralAttempt(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    ts: float = Field(default_factory=now)
    question_id: str
    story_id: int | None = None
    answer: str = ""
    feedback_json: str = "{}"


class SettingKV(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: str = ""
