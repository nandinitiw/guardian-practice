"""Load scenarios from disk. Public views never include ground truth."""
from __future__ import annotations

import functools
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

SCENARIO_ROOT = Path(__file__).resolve().parent


@dataclass
class Scenario:
    id: str
    path: Path
    manifest: dict[str, Any]
    script: dict[str, Any] = field(default_factory=dict)

    # ---- files -------------------------------------------------------
    def repo_files(self) -> dict[str, str]:
        return _read_tree(self.path / "repo")

    def reference_files(self) -> dict[str, str]:
        return _read_tree(self.path / "reference")

    def hidden_test_files(self) -> dict[str, str]:
        return _read_tree(self.path / "hidden_tests", prefix="hidden_tests")

    def read(self, rel: str) -> str:
        return (self.path / rel).read_text()

    @property
    def readonly(self) -> list[str]:
        return list(self.manifest.get("readonly_files", []))

    @property
    def phases(self) -> list[dict[str, Any]]:
        return self.manifest.get("phases", [])

    def phase_ids(self) -> list[str]:
        return [p["id"] for p in self.phases]

    def business_rules(self) -> str:
        return (self.path / "repo" / self.manifest["business_rules_file"]).read_text()

    def review_artifact(self) -> str:
        return self.read(self.manifest["review_artifact"])

    def review_ground_truth(self) -> dict[str, Any]:
        return yaml.safe_load(self.read(self.manifest["review_ground_truth"]))

    def traps(self) -> list[dict[str, Any]]:
        return self.manifest.get("ai_traps", [])

    def trap(self, trap_id: str) -> dict[str, Any] | None:
        return next((t for t in self.traps() if t["id"] == trap_id), None)

    def visible_test_path(self) -> str:
        return self.manifest["visible_tests"]

    def hidden_test_path(self) -> str:
        return self.manifest["hidden_tests"]

    def public(self) -> dict[str, Any]:
        """Brief + phases only. NEVER add ground truth here."""
        m = self.manifest
        return {
            "id": m["id"],
            "title": m["title"],
            "difficulty": m.get("difficulty", 1),
            "tags": m.get("tags", []),
            "est_minutes": m.get("est_minutes", 60),
            "question_type": m.get("question_type", "repository"),
            "brief": m.get("brief", ""),
            "business_rules_file": m.get("business_rules_file"),
            "entry_file": m.get("entry_file"),
            "phases": [{"id": p["id"], "title": p["title"], "target_minutes": p["target_minutes"]}
                       for p in self.phases],
        }


def _read_tree(root: Path, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    if not root.exists():
        return out
    for p in sorted(root.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and not p.name.startswith("."):
            rel = p.relative_to(root).as_posix()
            out[f"{prefix}/{rel}" if prefix else rel] = p.read_text()
    return out


def list_ids() -> list[str]:
    return sorted(p.parent.name for p in SCENARIO_ROOT.glob("*/scenario.yaml"))


@functools.lru_cache(maxsize=32)
def load(scenario_id: str) -> Scenario:
    path = SCENARIO_ROOT / scenario_id
    mf = path / "scenario.yaml"
    if not mf.exists():
        raise KeyError(f"unknown scenario {scenario_id!r}")
    manifest = yaml.safe_load(mf.read_text())
    script_path = path / "interviewer" / "script.yaml"
    script = yaml.safe_load(script_path.read_text()) if script_path.exists() else {}
    return Scenario(id=scenario_id, path=path, manifest=manifest, script=script)
