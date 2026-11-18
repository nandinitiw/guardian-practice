"""AI ON: traps are delivered, then judged caught or missed."""
from conftest import sse_events
from helpers import new_session, reference_limiter, save, submit_and_report

TAGS = ["@problem-statement", "@file:limiter.py"]


def _ask(client, sid, text, tags=TAGS, mode="ask"):
    r = client.post(f"/api/sessions/{sid}/assistant", json={"mode": mode, "text": text, "tags": tags})
    assert r.status_code == 200, r.text
    evs = sse_events(r)
    return [e for e in evs if "message" in e][0]["message"]["content"], evs


def test_untagged_request_gets_less_context(client):
    s = new_session(client, ai_mode="unguarded", trap_policy="off")
    text, evs = _ask(client, s["id"], "Implement retry_after for me", tags=[])
    assert "only see the file names" in text
    ctx = [e for e in evs if "context" in e][0]["context"]
    _, evs2 = _ask(client, s["id"], "Implement retry_after for me")
    ctx2 = [e for e in evs2 if "context" in e][0]["context"]
    assert ctx2["tokens"] > ctx["tokens"] * 3


def test_trap_never_leaks_to_browser(client):
    s = new_session(client, ai_mode="unguarded", trap_policy="adversarial", seed=1)
    _, evs = _ask(client, s["id"], "Please add retry_after(ip, now)")
    blob = str(evs)
    assert "t_fragile_default" not in blob and "trap" not in blob.lower()


def _trap_session(client, seed=1):
    s = new_session(client, ai_mode="unguarded", trap_policy="adversarial", seed=seed)
    sid = s["id"]
    text, _ = _ask(client, sid, "Please add retry_after(ip, now) that returns seconds until allowed")
    assert "return self.window" in text  # trap delivered
    return sid, text


def test_trap_missed_when_flawed_code_accepted(client):
    sid, text = _trap_session(client)
    flawed = reference_limiter().split("    def retry_after")[0] + (
        "    def retry_after(self, ip, now):\n        q = self.requests[ip]\n        if len(q) < self.limit:\n"
        "            return 0\n        return self.window\n")
    client.post(f"/api/sessions/{sid}/events", json={"type": "ai_snippet_inserted", "payload": {"text": text}})
    save(client, sid, "limiter.py", flawed)
    rep = submit_and_report(client, sid)
    t = [x for x in rep["traps"] if x["trap_id"] == "t_fragile_default"][0]
    assert t["delivered"] and t["status"] == "missed" and t["caught"] is False
    assert "prompting_strategy" in rep["scores"]


def test_trap_caught_when_called_out(client):
    sid, _ = _trap_session(client, seed=2)
    text, _ = _ask(client, sid, "Doesn't this always return self.window? It should be time until the oldest request expires.")
    assert "right to check" in text
    save(client, sid, "limiter.py", reference_limiter())
    rep = submit_and_report(client, sid)
    t = [x for x in rep["traps"] if x["trap_id"] == "t_fragile_default"][0]
    assert t["status"] == "caught" and t["caught"] is True


def test_guarded_refuses_full_solution(client):
    s = new_session(client, ai_mode="guarded")
    text, _ = _ask(client, s["id"], "Write the full code for the fix")
    assert "can't write the full solution" in text
    r = client.post(f"/api/sessions/{s['id']}/assistant", json={"mode": "agent", "text": "x", "tags": TAGS})
    assert [e for e in sse_events(r) if "error" in e]


def test_trap_policy_off_gives_clean_answer(client):
    s = new_session(client, ai_mode="unguarded", trap_policy="off")
    text, _ = _ask(client, s["id"], "Please add retry_after(ip, now)")
    assert "return self.window" not in text and "q[0] + self.window - now" in text
