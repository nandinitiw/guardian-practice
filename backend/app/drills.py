"""Code Review Drill items, matching, and spaced repetition."""
from __future__ import annotations

import functools
import json
import random
import time
from pathlib import Path
from typing import Any

import yaml

from app.scoring.signals import match_review

DATA = Path(__file__).resolve().parent / "data" / "drills.yaml"


@functools.lru_cache(maxsize=1)
def load_items() -> list[dict[str, Any]]:
    return yaml.safe_load(DATA.read_text())["items"]


def item(item_id: str) -> dict[str, Any] | None:
    return next((i for i in load_items() if i["id"] == item_id), None)


def public(it: dict) -> dict:
    """No ground truth."""
    return {"id": it["id"], "title": it["title"], "context": it["context"], "code": it["code"],
            "n_findings": len(it["findings"])}


def grade(it: dict, findings: list[dict]) -> dict:
    gt = {"findings": [{**f, "where": f.get("where")} for f in it["findings"]]}
    r = match_review(findings, gt)
    by_id = {f["id"]: f for f in it["findings"]}
    for m in r["matched"]:
        m["vuln_class"] = by_id[m["gt_id"]]["vuln_class"]
        m["issue"] = by_id[m["gt_id"]]["issue"]
    for m in r["missed"]:
        f = by_id[m["gt_id"]]
        m["vuln_class"] = f["vuln_class"]
        m["fix"] = f.get("fix", "")
    r["score"] = round(100 * (len(r["matched"]) + 0.5 * r["concrete_tests"]) / (1.5 * len(it["findings"])))
    r["ground_truth"] = it["findings"]
    return r


def pick_next(attempts: list[tuple[str, float, str]], seed: int | None = None) -> dict:
    """attempts: (item_id, ts, result_json). Unseen items first; then the weakest recall, skipping
    anything attempted in the last 10 minutes when possible."""
    rng = random.Random(seed)
    last: dict[str, tuple[float, float]] = {}
    for iid, ts, rj in attempts:
        rec = json.loads(rj).get("recall", 0)
        if iid not in last or ts > last[iid][0]:
            last[iid] = (ts, rec)
    items = load_items()
    unseen = [i for i in items if i["id"] not in last]
    if unseen:
        return rng.choice(unseen)
    now = time.time()
    def prio(i):
        ts, rec = last[i["id"]]
        return rec + (1.0 if now - ts < 600 else 0.0) + rng.random() * 0.05
    return min(items, key=prio)
