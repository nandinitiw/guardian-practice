"""Scenario validator. CLI: python -m app.scenarios.validate [<id> ...]  (no id = all)."""
from __future__ import annotations

import sys
from typing import Any

from app.sandbox.runner import apply_patch, run_pytest
from app.scenarios import loader

REQUIRED_KEYS = ["id", "title", "language", "brief", "business_rules_file", "visible_tests",
                 "hidden_tests", "phases", "bugs", "rubric_weights", "review_artifact",
                 "review_ground_truth"]


def _names(refs: list[str], kind: str) -> list[str]:
    out = []
    for r in refs:
        r = r.split("->")[-1].strip()
        if r.startswith(kind + ":"):
            out.append(r.split(":", 1)[1].strip())
    return out


def validate(scenario_id: str) -> dict[str, Any]:
    errors: list[str] = []
    checks: list[str] = []
    try:
        sc = loader.load(scenario_id)
    except Exception as e:  # noqa: BLE001
        return {"id": scenario_id, "ok": False, "errors": [f"load failed: {e}"], "checks": []}
    m = sc.manifest

    # 1. schema + files
    for k in REQUIRED_KEYS:
        if k not in m:
            errors.append(f"manifest missing key: {k}")
    if errors:
        return {"id": scenario_id, "ok": False, "errors": errors, "checks": checks}
    repo = sc.repo_files()
    for rel in [m["business_rules_file"], m["visible_tests"], *m.get("readonly_files", [])]:
        if rel not in repo:
            errors.append(f"repo file missing: {rel}")
    for rel in [m["hidden_tests"], m["review_artifact"], m["review_ground_truth"]]:
        if not (sc.path / rel).exists():
            errors.append(f"scenario file missing: {rel}")
    for t in sc.traps():
        for k in ("id", "trigger", "kind", "flaw", "signature", "canned"):
            if k not in t:
                errors.append(f"trap {t.get('id')} missing {k}")
        if "canned" in t and not (sc.path / t["canned"]).exists():
            errors.append(f"trap canned file missing: {t['canned']}")
    if not sc.reference_files():
        errors.append("reference/ is empty")
    checks.append("schema and files")
    if errors:
        return {"id": scenario_id, "ok": False, "errors": errors, "checks": checks}

    hidden = sc.hidden_test_files()
    vis_path, hid_path = m["visible_tests"], m["hidden_tests"]
    exp = m.get("expected_on_start", {})

    # 2. visible tests on start
    start_vis = run_pytest(repo, [vis_path])
    expected_vis_fail = set(exp.get("visible_fail", [])) | {
        n for b in m["bugs"] for n in _names(b.get("exposes_with", []), "visible")}
    actual_vis_fail = set(start_vis["failed"])
    if actual_vis_fail != expected_vis_fail:
        errors.append(f"start visible failures {sorted(actual_vis_fail)} != expected {sorted(expected_vis_fail)}")
    if not start_vis["results"]:
        errors.append("visible tests did not run on start repo: " + start_vis["stdout"][-500:])
    checks.append("visible tests on starting repo")

    # 3. hidden tests on start
    start_hid = run_pytest({**repo, **hidden}, [hid_path])
    must_fail = set(exp.get("hidden_fail", []))
    for b in m["bugs"]:
        if not b.get("masked_by"):
            must_fail |= set(_names(b.get("exposes_with", []), "hidden"))
    must_fail |= set(m.get("extension", {}).get("tests", []))
    missing = must_fail - set(start_hid["failed"])
    if missing:
        errors.append(f"hidden tests should fail on start but passed/missing: {sorted(missing)}")
    for name in exp.get("hidden_pass_masked", []):
        if name not in start_hid["passed"]:
            errors.append(f"masked test {name} expected to pass on start (masked) but did not")
    checks.append("hidden tests on starting repo")

    # 4. reference passes everything
    ref = {**repo, **sc.reference_files(), **hidden}
    ref_run = run_pytest(ref, [vis_path, hid_path])
    if ref_run["failed"] or not ref_run["passed"]:
        errors.append(f"reference failed: {ref_run['failed']} {ref_run['stdout'][-500:] if not ref_run['passed'] else ''}")
    checks.append("reference passes all tests")

    # 5. wrong fixes
    for wf in m.get("trap_wrong_fixes", []):
        if "patch" not in wf:
            continue
        try:
            patched = apply_patch(repo, sc.read(wf["patch"]))
        except Exception as e:  # noqa: BLE001
            errors.append(f"wrong fix {wf['id']}: patch failed: {e}")
            continue
        r = run_pytest({**patched, **hidden}, [vis_path, hid_path])
        for n in _names(wf.get("exposes_with", []), "hidden"):
            if n not in r["failed"]:
                errors.append(f"wrong fix {wf['id']}: hidden test {n} should fail but passed")
        vis_names = {t["name"] for t in run_pytest(repo, [vis_path])["results"]}
        if set(r["failed"]) & vis_names:
            errors.append(f"wrong fix {wf['id']}: should pass visible tests (it's a *plausible* wrong fix)")
    checks.append("wrong fixes caught by hidden tests")

    # 5b. partial fixes
    for pf in m.get("partial_fixes", []):
        try:
            patched = apply_patch(repo, sc.read(pf["patch"]))
        except Exception as e:  # noqa: BLE001
            errors.append(f"partial fix {pf['id']}: patch failed: {e}")
            continue
        rv = run_pytest(patched, [vis_path])
        if rv["failed"] or not rv["passed"]:
            errors.append(f"partial fix {pf['id']}: visible tests should pass, failed {rv['failed']}")
        rh = run_pytest({**patched, **hidden}, [hid_path])
        for n in _names(pf.get("still_fails", []), "hidden"):
            if n not in rh["failed"]:
                errors.append(f"partial fix {pf['id']}: {n} should still fail")
    checks.append("partial fixes expose masked bugs")

    # 6. review ground truth
    gt = sc.review_ground_truth()
    fs = gt.get("findings", [])
    if len(fs) < 3:
        errors.append("review ground truth needs >= 3 findings")
    for f in fs:
        if not f.get("test_idea"):
            errors.append(f"review finding {f.get('id')} missing test_idea")
    checks.append("review ground truth")

    # 7. traps: canned flawed answers contain the flaw; clean answers don't
    import re as _re
    for t in sc.traps():
        canned = sc.read(t["canned"])
        if not _re.search(t["signature"], canned):
            errors.append(f"trap {t['id']}: signature not found in its canned response")
        for entry in m.get("assistant_clean", []):
            if _re.search(t["signature"], sc.read(entry["file"])):
                errors.append(f"clean answer {entry['file']} contains trap {t['id']}'s flaw")
    checks.append("trap signatures")

    return {"id": scenario_id, "ok": not errors, "errors": errors, "checks": checks}


def main(argv: list[str]) -> int:
    ids = argv or loader.list_ids()
    bad = 0
    for sid in ids:
        rep = validate(sid)
        status = "PASS" if rep["ok"] else "FAIL"
        print(f"[{status}] {sid}")
        for c in rep["checks"]:
            print(f"    ok: {c}")
        for e in rep["errors"]:
            print(f"    ERROR: {e}")
        bad += not rep["ok"]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
