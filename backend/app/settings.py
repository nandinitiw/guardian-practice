"""App settings from env (.env supported). Runtime-overridable values live in the Settings table."""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")), extra="ignore"
    )

    anthropic_api_key: str = ""
    interviewer_model: str = "claude-sonnet-5-5"
    assistant_model: str = "claude-sonnet-5-5"
    grader_model: str = "claude-opus-5-5"
    fast_model: str = "claude-haiku-5-5"
    assistant_model_choices: str = "claude-sonnet-5-5,claude-opus-5-5,claude-haiku-5-5"
    max_session_usd: float = 3.00
    sandbox_timeout_sec: int = 15
    onsite_date: str = "2026-11-11"
    onsite_label: str = "PANW onsite"
    database_url: str = f"sqlite:///{BACKEND_DIR / 'guardian.db'}"
    force_scripted: bool = False   # set FORCE_SCRIPTED=1 to ignore the API key (tests use this)

    @property
    def llm_enabled(self) -> bool:
        return bool(self.anthropic_api_key) and not self.force_scripted


settings = Settings()
