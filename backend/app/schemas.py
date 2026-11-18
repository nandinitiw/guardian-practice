from __future__ import annotations

from pydantic import BaseModel, Field


class SessionCreate(BaseModel):
    scenario_id: str = "rate_limiter"
    ai_mode: str = Field("off", pattern="^(off|guarded|unguarded)$")
    question_type: str = Field("repository", pattern="^(coding|repository)$")
    trap_policy: str = Field("realistic", pattern="^(off|realistic|adversarial)$")
    strictness: str = Field("standard", pattern="^(gentle|standard|tough)$")
    duration_min: int = Field(60, ge=5, le=120)
    hint_budget: int = Field(3, ge=0, le=10)
    seed: int | None = None


class FileSave(BaseModel):
    path: str
    content: str
    kind: str = "autosave"


class FileRename(BaseModel):
    path: str
    new_path: str


class RunReq(BaseModel):
    kind: str = Field("tests", pattern="^(tests|file)$")
    path: str | None = None


class TextReq(BaseModel):
    text: str = Field(..., min_length=1, max_length=8000)


class AssistantReq(BaseModel):
    mode: str = Field("ask", pattern="^(plan|ask|agent)$")
    text: str = Field(..., min_length=1, max_length=8000)
    tags: list[str] = Field(default_factory=list)
    selection: str = ""
    open_file: str = ""
    model: str | None = None


class ClientEvent(BaseModel):
    type: str
    payload: dict = Field(default_factory=dict)


class Finding(BaseModel):
    issue: str = ""
    location: str = ""
    severity: str = "medium"
    impact: str = ""
    test: str = ""
    fix: str = ""


class ReviewReq(BaseModel):
    findings: list[Finding] = Field(default_factory=list)
    overall: str = ""
    final: bool = True


class PadReq(BaseModel):
    notes: str | None = None
    scratchpad: str | None = None
