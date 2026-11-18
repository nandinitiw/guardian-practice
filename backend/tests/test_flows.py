"""Phase 1 acceptance tests (scripted mode, no API key)."""
from conftest import sse_events
from helpers import new_session, partial_fix_limiter, reference_limiter, save, submit_and_report, wrong_fix_limiter


def test_starting_repo_has_one_failing_visible_test(client):
    s = new_session(client)
    r = client.post(f"/api/sessions/{s['id']}/run", json={"kind": "tests"}).json()
    assert r["failed"] == ["test_blocks_after_limit"]
    assert "test_ips_are_independent" in r["passed"]


def test_reference_solution_passes_everything_and_report_has_scores(client):
    s = new_session(client)
    sid = s["id"]
    client.post(f"/api/sessions/{sid}/chat", json={"text": "I'm a CMU sophomore; happy to start."})
    client.post(f"/api/sessions/{sid}/narrate", json={"text": "Does a request exactly window seconds old count?"})
    client.post(f"/api/sessions/{sid}/narrate", json={"text": "I expect the > check lets limit+1 through because len is checked before append. Invariant: deque holds at most limit allowed timestamps."})
    save(client, sid, "limiter.py", reference_limiter())
    r = client.post(f"/api/sessions/{sid}/run", json={"kind": "tests"}).json()
    assert not r["failed"] and len(r["passed"]) == 2
    rep = submit_and_report(client, sid)
    assert not rep["tests"]["hidden"]["failed"]
    assert len(rep["tests"]["hidden"]["passed"]) == 7
    assert set(rep["scores"]) >= {"comprehension", "debugging", "extensibility", "verification", "security_review", "communication"}
    assert all(1 <= v <= 4 for v in rep["scores"].values())
    assert all(b["fixed"] for b in rep["outcomes"]["bugs"])
    assert rep["outcomes"]["compat_ok"]
    assert rep["files"]["reference"]["limiter.py"]
    assert rep["transcript"]
    assert rep["weighted_total"] > 0


def test_wrong_fix_is_named_in_report(client):
    s = new_session(client)
    sid = s["id"]
    save(client, sid, "limiter.py", wrong_fix_limiter())
    r = client.post(f"/api/sessions/{sid}/run", json={"kind": "tests"}).json()
    assert not r["failed"], "the wrong fix must look fine on the visible tests"
    rep = submit_and_report(client, sid)
    assert "test_denied_requests_not_recorded" in rep["tests"]["hidden"]["failed"]
    labels = [w["label"] for w in rep["outcomes"]["wrong_fixes"]]
    assert any("denied" in lb.lower() and "lockout" in lb.lower() for lb in labels)
    text = " ".join(i["point"] + i["why"] + i["drill"] for i in rep["improvements"]) + " ".join(rep["next_drills"])
    assert "retry" in text.lower()
    assert rep["scores"]["debugging"] <= 2


def test_partial_fix_is_detected(client):
    s = new_session(client)
    sid = s["id"]
    save(client, sid, "limiter.py", partial_fix_limiter())
    rep = submit_and_report(client, sid)
    assert rep["outcomes"]["partial_fixes"], rep["outcomes"]
    assert "test_window_boundary" in rep["tests"]["hidden"]["failed"]


def test_readonly_file_cannot_be_edited(client):
    s = new_session(client)
    r = client.post(f"/api/sessions/{s['id']}/files", json={"path": "docs/business_rules.md", "content": "x"})
    assert r.status_code == 403


def test_locked_after_submit(client):
    s = new_session(client)
    client.post(f"/api/sessions/{s['id']}/submit?sync=true")
    r = client.post(f"/api/sessions/{s['id']}/files", json={"path": "limiter.py", "content": "x"})
    assert r.status_code == 409


def test_hint_ladder_and_budget(client):
    s = new_session(client, hint_budget=2)
    sid = s["id"]
    a = client.post(f"/api/sessions/{sid}/hint").json()
    b = client.post(f"/api/sessions/{sid}/hint").json()
    c = client.post(f"/api/sessions/{sid}/hint").json()
    assert a["message"]["content"] != b["message"]["content"]
    assert c["hints_used"] == 2 and "rather not" in c["message"]["content"]


def test_interviewer_scripted_chat_streams(client):
    s = new_session(client)
    sid = s["id"]
    evs = sse_events(client.post(f"/api/sessions/{sid}/chat", json={"text": "Hi! I enjoy debugging."}))
    assert any("delta" in e for e in evs) and evs[-1] == {"done": True}
    state = client.get(f"/api/sessions/{sid}").json()
    assert state["phase"] == "comprehension"
    evs = sse_events(client.post(f"/api/sessions/{sid}/chat", json={"text": "What happens at exactly t = window?"}))
    msg = [e for e in evs if "message" in e][0]["message"]["content"]
    assert "Rule 2" in msg


def test_assistant_forbidden_in_ai_off(client):
    s = new_session(client)
    r = client.post(f"/api/sessions/{s['id']}/assistant", json={"mode": "ask", "text": "help"})
    assert r.status_code == 403


def test_deterministic_event_types(client):
    def run():
        s = new_session(client, ai_mode="unguarded", trap_policy="adversarial", seed=3)
        sid = s["id"]
        client.post(f"/api/sessions/{sid}/chat", json={"text": "ready"})
        client.post(f"/api/sessions/{sid}/assistant", json={"mode": "ask", "text": "add retry_after",
                                                            "tags": ["@problem-statement", "@file:limiter.py"]})
        client.post(f"/api/sessions/{sid}/run", json={"kind": "tests"})
        from app.db import engine
        from sqlmodel import Session as DB

        from app import core
        with DB(engine) as db:
            return [e.type for e in core.events(db, sid)]

    assert run() == run()
