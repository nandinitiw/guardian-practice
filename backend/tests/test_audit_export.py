import json

import pytest
from helpers import save, submit_and_report

from app.sandbox.runner import apply_patch
from app.scenarios import loader


def new(client, **kw):
    r = client.post("/api/sessions", json={"scenario_id": "audit_export", "ai_mode": "off", "seed": 5, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_reference_passes_and_all_bugs_fixed(client):
    s = new(client)
    sc = loader.load("audit_export")
    for path, content in sc.reference_files().items():
        save(client, s["id"], path, content)
    rep = submit_and_report(client, s["id"])
    assert not rep["tests"]["hidden"]["failed"] and not rep["tests"]["visible"]["failed"]
    assert all(b["fixed"] for b in rep["outcomes"]["bugs"]), rep["outcomes"]["bugs"]
    assert rep["outcomes"]["compat_ok"]


def test_tenant_only_check_is_named(client):
    s = new(client)
    sc = loader.load("audit_export")
    fixed = apply_patch(sc.repo_files(), sc.read("patches/wrong_fix.patch"))
    save(client, s["id"], "exporter.py", fixed["exporter.py"])
    rep = submit_and_report(client, s["id"])
    assert [w["id"] for w in rep["outcomes"]["wrong_fixes"]] == ["tenant_check_only"]
    assert any(d["title"] == "Authorization truth table" for d in rep["draw_this"])


def test_visible_only_fix_is_partial(client):
    s = new(client)
    sc = loader.load("audit_export")
    fixed = apply_patch(sc.repo_files(), sc.read("patches/fix_authz_only.patch"))
    save(client, s["id"], "exporter.py", fixed["exporter.py"])
    rep = submit_and_report(client, s["id"])
    assert [p["id"] for p in rep["outcomes"]["partial_fixes"]] == ["fix_authz_only"]
    assert not [b for b in rep["outcomes"]["bugs"] if b["id"] == "sql_injection"][0]["fixed"]


def test_scripted_clarify_is_scenario_specific(client):
    s = new(client)
    client.post(f"/api/sessions/{s['id']}/chat", json={"text": "ready"})
    from conftest import sse_events
    evs = sse_events(client.post(f"/api/sessions/{s['id']}/chat", json={"text": "Can a viewer export?"}))
    msg = [e for e in evs if "message" in e][0]["message"]["content"]
    assert "Rule 1" in msg


@pytest.mark.parametrize("sid", loader.list_ids())
def test_public_endpoints_never_leak_ground_truth(client, sid):
    sc = loader.load(sid)
    m = sc.manifest
    secrets = {b["id"] for b in m["bugs"]} | {t["id"] for t in m.get("ai_traps", [])}
    secrets |= {w["id"] for w in m.get("trap_wrong_fixes", [])} | {f["id"] for f in sc.review_ground_truth()["findings"]}
    secrets |= {n for n in json.dumps(sc.hidden_test_files()).split() if n.startswith("test_") and "(" in n}
    secrets = {x.split("(")[0] for x in secrets}
    r = client.post("/api/sessions", json={"scenario_id": sid, "ai_mode": "unguarded"}).json()
    client.post(f"/api/sessions/{r['id']}/review/start")
    bodies = [client.get(f"/api/sessions/{r['id']}").text, client.get(f"/api/scenarios/{sid}").text,
              client.get(f"/api/sessions/{r['id']}/review_artifact").text,
              client.post(f"/api/sessions/{r['id']}/run", json={"kind": "tests"}).text]
    for body in bodies:
        for sec in secrets:
            assert sec not in body, (sid, sec)
