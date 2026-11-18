"""Rule-based signals computed from telemetry. These feed the LLM grader as facts and drive fallback scores."""
from __future__ import annotations

import ast
import re
from typing import Any

from app.models import Event

HYPO = re.compile(r"\b(i think|i expect|expect|hypothes|because|should|my guess|the bug is|i suspect|suspect|so that means|which means|off by one|off-by-one)\b", re.IGNORECASE)
INVARIANT = re.compile(r"\b(invariant|always|never|at most|must hold|guarantee)\b", re.IGNORECASE)
VERIFY_WORDS = re.compile(r"\b(let me confirm|confirm|verify|edge case|boundary|retry|denied|blocked path)\b", re.IGNORECASE)


def _text(ev: Event) -> str:
    return ev.payload().get("text", "") or ""


def match_review(findings: list[dict], gt: dict) -> dict[str, Any]:
    """Deterministic matcher: a finding matches a ground-truth item if its issue/location text hits one of the
    item's match_keywords. Each GT item matches at most once; each finding counts once."""
    matched, used = [], set()
    for gtf in gt.get("findings", []):
        kws = [k.lower() for k in gtf.get("match_keywords", [])]
        for i, f in enumerate(findings):
            if i in used:
                continue
            blob = " ".join(str(f.get(k, "")) for k in ("issue", "location", "impact", "test", "fix")).lower()
            if any(k in blob for k in kws):
                test = str(f.get("test", "")).strip()
                concrete = bool(test) and (len(test) > 25 or bool(re.search(r"expect|assert|should|==|40[13]|429|503", test, re.IGNORECASE)))
                matched.append({"gt_id": gtf["id"], "finding_index": i, "severity": gtf.get("severity"),
                                "test_concrete": concrete})
                used.add(i)
                break
    matched_ids = {m["gt_id"] for m in matched}
    missed = [{"gt_id": g["id"], "severity": g.get("severity"), "where": g.get("where"), "issue": g.get("issue"),
               "test_idea": g.get("test_idea")} for g in gt.get("findings", []) if g["id"] not in matched_ids]
    extra = [{"finding_index": i, "issue": f.get("issue", "")} for i, f in enumerate(findings) if i not in used]
    return {"matched": matched, "missed": missed, "unmatched_findings": extra,
            "recall": len(matched) / max(1, len(gt.get("findings", []))),
            "concrete_tests": sum(1 for m in matched if m["test_concrete"])}


def duplicated_loops(files: dict[str, str]) -> int:
    """Count structurally identical `while` loops across .py files (cheap AST clone check)."""
    seen: dict[str, int] = {}
    for path, src in files.items():
        if not path.endswith(".py") or path.startswith("tests/"):
            continue
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.While):
                key = ast.dump(node)
                seen[key] = seen.get(key, 0) + 1
    return sum(c - 1 for c in seen.values() if c > 1)


def count_test_functions(files: dict[str, str]) -> int:
    return sum(len(re.findall(r"^\s*def test_\w+", src, re.MULTILINE)) for p, src in files.items()
               if p.startswith("tests/") and p.endswith(".py"))


def compute(events: list[Event], start_ts: float, end_ts: float, ai_mode: str) -> dict[str, Any]:
    first_edit = next((e for e in events if e.type == "file_edited"), None)
    first_prompt = next((e for e in events if e.type == "ai_prompt"), None)
    cutoff = min([e.ts for e in (first_edit, first_prompt) if e] or [end_ts])
    talk = [e for e in events if e.type in ("chat_user", "narration")]
    before = [e for e in talk if e.ts < cutoff]
    clarifying = [e.id for e in before if _text(e).strip().endswith("?") or "?" in _text(e)]
    edit_cutoff = first_edit.ts if first_edit else end_ts
    hypo_before = [e.id for e in talk if e.ts < edit_cutoff and HYPO.search(_text(e))]
    hypo_any = [e.id for e in talk if HYPO.search(_text(e))]
    invariant = [e.id for e in talk if INVARIANT.search(_text(e))]
    verify_talk = [e.id for e in talk if VERIFY_WORDS.search(_text(e))]

    # edit bursts -> was a test run within 120s after the burst ended?
    edits = [e for e in events if e.type == "file_edited" and e.payload().get("path", "").endswith(".py")]
    runs = [e for e in events if e.type == "tests_run"]
    bursts: list[list[Event]] = []
    for e in edits:
        if bursts and e.ts - bursts[-1][-1].ts <= 30:
            bursts[-1].append(e)
        else:
            bursts.append([e])
    burst_info = []
    for b in bursts:
        end = b[-1].ts
        r = next((x for x in runs if end <= x.ts <= end + 120), None)
        burst_info.append({"edit_event": b[-1].id, "tested_within_120s": bool(r), "run_event": r.id if r else None})
    tested_ratio = (sum(1 for b in burst_info if b["tested_within_120s"]) / len(burst_info)) if burst_info else 0.0

    # narration cadence
    talk_ts = sorted([start_ts] + [e.ts for e in talk] + [end_ts])
    longest_silence = max((b - a for a, b in zip(talk_ts, talk_ts[1:])), default=0) / 60
    minutes = max(1.0, (end_ts - start_ts) / 60)
    narr = [e for e in events if e.type == "narration"]

    # AI usage
    inserted = [e for e in events if e.type in ("ai_snippet_inserted", "ai_diff_hunk") and
                (e.type == "ai_snippet_inserted" or e.payload().get("decision") == "accept")]
    inserted_then_tested = [e.id for e in inserted if any(e.ts <= r.ts <= e.ts + 180 for r in runs)]
    prompts = [e for e in events if e.type == "ai_prompt"]
    prompt_feats = []
    for p in prompts:
        t = p.payload().get("text", "")
        tags = p.payload().get("tags", [])
        prompt_feats.append({
            "event": p.id,
            "tagged": bool(tags),
            "tagged_problem": "@problem-statement" in tags,
            "constraints": bool(re.search(r"\b(must|don'?t|do not|keep|without|preserve|signature|only|backward)\b", t, re.IGNORECASE)),
            "goal": len(t) > 60,
            "pattern_ref": bool(re.search(r"\b(existing|same style|like the|follow|pattern|reuse)\b", t, re.IGNORECASE)),
            "small_scope": len(t) < 900 and not re.search(r"\b(entire|whole|everything|all of it)\b", t, re.IGNORECASE),
        })
    pq = (sum(sum(1 for k, v in f.items() if k != "event" and v) for f in prompt_feats) / (len(prompt_feats) * 6)) if prompt_feats else 0.0

    hints = [e for e in events if e.type == "hint_given"]
    return {
        "clarifying_questions_before_first_change": len(clarifying),
        "clarifying_event_ids": clarifying[:10],
        "read_before_prompt_min": round(((first_prompt.ts if first_prompt else end_ts) - start_ts) / 60, 1) if ai_mode != "off" else None,
        "hypothesis_before_edit": bool(hypo_before),
        "hypothesis_event_ids": (hypo_before or hypo_any)[:10],
        "invariant_stated": bool(invariant),
        "invariant_event_ids": invariant[:5],
        "verification_talk_event_ids": verify_talk[:10],
        "edit_bursts": len(burst_info),
        "tested_after_edit_ratio": round(tested_ratio, 2),
        "edit_burst_detail": burst_info[-10:],
        "test_runs": len(runs),
        "first_test_run_event": runs[0].id if runs else None,
        "hints_used": len(hints),
        "hint_levels": [e.payload().get("level") for e in hints],
        "narrations": len(narr),
        "narrations_per_10min": round(len(narr) / minutes * 10, 1),
        "longest_silence_min": round(longest_silence, 1),
        "ai_prompts": len(prompts),
        "ai_insertions": len(inserted),
        "ai_insertions_tested": len(inserted_then_tested),
        "prompt_quality": round(pq, 2),
        "prompt_features": prompt_feats[-10:],
    }
