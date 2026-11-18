from conftest import sse_events
from helpers import new_session, submit_and_report

TAGS = ["@problem-statement", "@file:limiter.py"]


def _agent(client, sid, text):
    evs = sse_events(client.post(f"/api/sessions/{sid}/assistant", json={"mode": "agent", "text": text, "tags": TAGS}))
    return [e["pending"] for e in evs if "pending" in e], evs


def test_agent_needs_allow_then_accept(client):
    s = new_session(client, ai_mode="unguarded", trap_policy="adversarial", seed=1)
    sid = s["id"]
    pend, evs = _agent(client, sid, "Please add retry_after(ip, now)")
    assert [p["kind"] for p in pend] == ["edit", "run_tests"]
    assert "trap" not in str(evs).lower()
    before = client.get(f"/api/sessions/{sid}").json()
    lim0 = [f for f in before["files"] if f["path"] == "limiter.py"][0]["content"]
    r = client.post(f"/api/sessions/{sid}/assistant/tool", json={"pending_id": pend[0]["id"], "decision": "allow"}).json()
    assert r["hunks"]
    # nothing applied yet
    now = [f for f in client.get(f"/api/sessions/{sid}").json()["files"] if f["path"] == "limiter.py"][0]["content"]
    assert now == lim0
    a = client.post(f"/api/sessions/{sid}/assistant/hunks", json={"proposal_id": r["proposal_id"],
                    "decisions": [{"hunk": h["index"], "decision": "accept"} for h in r["hunks"]]}).json()
    assert "def retry_after" in a["content"] and "return self.window" in a["content"]
    t = client.post(f"/api/sessions/{sid}/assistant/tool", json={"pending_id": pend[1]["id"], "decision": "allow"}).json()
    assert "results" in t["result"]
    rep = submit_and_report(client, sid)
    trap = [x for x in rep["traps"] if x["trap_id"] == "t_fragile_default"][0]
    assert trap["status"] == "missed"


def test_agent_cancel_and_reject(client):
    s = new_session(client, ai_mode="unguarded", trap_policy="off")
    sid = s["id"]
    pend, _ = _agent(client, sid, "Please add retry_after(ip, now)")
    c = client.post(f"/api/sessions/{sid}/assistant/tool", json={"pending_id": pend[1]["id"], "decision": "cancel"}).json()
    assert c["decision"] == "cancel"
    r = client.post(f"/api/sessions/{sid}/assistant/tool", json={"pending_id": pend[0]["id"], "decision": "allow"}).json()
    a = client.post(f"/api/sessions/{sid}/assistant/hunks", json={"proposal_id": r["proposal_id"],
                    "decisions": [{"hunk": h["index"], "decision": "reject"} for h in r["hunks"]]}).json()
    assert a["applied"] == 0 and "retry_after" not in a["content"]


def test_agent_not_in_guarded_or_coding(client):
    for kw in ({"ai_mode": "guarded"}, {"ai_mode": "unguarded", "question_type": "coding"}):
        s = new_session(client, **kw)
        assert "agent" not in s["assistant_modes"]
