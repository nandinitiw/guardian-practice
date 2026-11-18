"""Every scenario: reference -> all green and all bugs fixed; wrong fix -> named; partial fix -> named;
scripted clarifying answer is scenario-specific; scripted agent proposes a valid edit."""
import ast

import pytest
from conftest import sse_events
from helpers import save, submit_and_report

from app.sandbox.runner import apply_patch
from app.scenarios import loader

IDS = loader.list_ids()


def new(client, sid, **kw):
    r = client.post("/api/sessions", json={"scenario_id": sid, "ai_mode": "off", "seed": 11, **kw})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize("sid", IDS)
def test_reference_scores_clean(client, sid):
    s = new(client, sid)
    for path, content in loader.load(sid).reference_files().items():
        if path not in loader.load(sid).readonly:
            save(client, s["id"], path, content)
    rep = submit_and_report(client, s["id"])
    assert not rep["tests"]["hidden"]["failed"] and not rep["tests"]["visible"]["failed"]
    assert all(b["fixed"] for b in rep["outcomes"]["bugs"]), rep["outcomes"]["bugs"]
    assert rep["outcomes"]["compat_ok"] and not rep["outcomes"]["wrong_fixes"] and not rep["outcomes"]["partial_fixes"]


@pytest.mark.parametrize("sid", IDS)
def test_wrong_and_partial_fixes_are_named(client, sid):
    sc = loader.load(sid)
    for kind, key in (("trap_wrong_fixes", "wrong_fixes"), ("partial_fixes", "partial_fixes")):
        for fx in sc.manifest.get(kind, []):
            s = new(client, sid)
            patched = apply_patch(sc.repo_files(), sc.read(fx["patch"]))
            for path, content in patched.items():
                if sc.repo_files().get(path) != content:
                    save(client, s["id"], path, content)
            rep = submit_and_report(client, s["id"])
            assert fx["id"] in [w["id"] for w in rep["outcomes"][key]], (sid, fx["id"], rep["outcomes"])
            if fx.get("draw"):
                assert fx["draw"]["title"] in [d["title"] for d in rep["draw_this"]]


@pytest.mark.parametrize("sid", IDS)
def test_scripted_clarify_uses_scenario_script(client, sid):
    sc = loader.load(sid)
    s = new(client, sid)
    client.post(f"/api/sessions/{s['id']}/chat", json={"text": "ready"})
    first = sc.script["clarify"][0]
    import re
    word = next(w for w in re.split(r"[|\\\\()]", first["pattern"]) if w.isalpha() and len(w) > 3)
    evs = sse_events(client.post(f"/api/sessions/{s['id']}/chat", json={"text": f"Question about {word}?"}))
    msg = [e for e in evs if "message" in e][0]["message"]["content"]
    assert msg in [c["answer"] for c in sc.script["clarify"]], (sid, word, msg)


@pytest.mark.parametrize("sid", IDS)
def test_scripted_agent_proposes_parseable_edit(client, sid):
    sc = loader.load(sid)
    s = new(client, sid, ai_mode="unguarded", trap_policy="off")
    entry = sc.manifest["entry_file"]
    kw = sc.manifest["assistant_clean"][0]["keywords"][0]
    evs = sse_events(client.post(f"/api/sessions/{s['id']}/assistant", json={
        "mode": "agent", "text": f"please handle {kw}", "tags": ["@problem-statement", f"@file:{entry}"]}))
    pend = [e["pending"] for e in evs if "pending" in e]
    edits = [p for p in pend if p["kind"] == "edit"]
    assert edits, (sid, [e for e in evs if "message" in e])
    r = client.post(f"/api/sessions/{s['id']}/assistant/tool", json={"pending_id": edits[0]["id"], "decision": "allow"}).json()
    a = client.post(f"/api/sessions/{s['id']}/assistant/hunks", json={"proposal_id": r["proposal_id"],
                    "decisions": [{"hunk": h["index"], "decision": "accept"} for h in r["hunks"]]}).json()
    ast.parse(a["content"])
