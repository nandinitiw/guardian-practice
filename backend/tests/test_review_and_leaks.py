import json

from helpers import new_session, submit_and_report

from app.scenarios import loader

STRONG = [
    {"issue": "Trusts client-supplied X-Forwarded-For header; attacker can spoof and rotate it", "location": "client_key",
     "severity": "high", "test": "Send 100 requests with different X-Forwarded-For; expect 429 after limit"},
    {"issue": "Fails open: except Exception returns 200 when the limiter breaks", "location": "handle",
     "severity": "high", "test": "Make limiter.allow raise; assert response is 503 and error is logged"},
    {"issue": "Logs Authorization token and request.body (PII) in warning", "location": "logger.warning",
     "severity": "high", "test": "Capture logs with token abc123; assert 'abc123' not in logs"},
    {"issue": "SQL injection via string concatenation of X-Api-Key", "location": "db.execute",
     "severity": "critical", "test": "X-Api-Key: ' OR '1'='1 ; expect free plan and no error"},
    {"issue": "admin_override has no authentication or authorization", "location": "admin_override",
     "severity": "critical", "test": "Call without admin creds; expect 403"},
]
WEAK = [{"issue": "Variable names could be clearer", "location": "handle", "severity": "low", "test": ""},
        {"issue": "Missing docstrings", "location": "client_key", "severity": "low", "test": ""}]


def _review(client, findings):
    s = new_session(client)
    sid = s["id"]
    assert client.get(f"/api/sessions/{sid}/review_artifact").status_code == 403
    client.post(f"/api/sessions/{sid}/review/start")
    art = client.get(f"/api/sessions/{sid}/review_artifact").json()
    assert "X-Forwarded-For" in art["artifact"] and art["hypothetical"]
    r = client.post(f"/api/sessions/{sid}/review", json={"findings": findings, "overall": "x"})
    assert r.status_code == 200
    return submit_and_report(client, sid)


def test_strong_review_matches_at_least_4(client):
    rep = _review(client, STRONG)
    assert len(rep["review"]["matched"]) >= 4
    assert rep["scores"]["security_review"] >= 3


def test_weak_review_matches_fewer_than_2(client):
    rep = _review(client, WEAK)
    assert len(rep["review"]["matched"]) < 2
    assert rep["review"]["missed"][0]["test_idea"]


def _secrets():
    sc = loader.load("rate_limiter")
    m = sc.manifest
    out = {"off_by_one_limit", "window_boundary", "record_denied_requests", "fix_limit_only", "spoofable_client_key",
           "missing_authz_admin", "_evict", "purge_idle", "test_window_boundary", "test_denied_requests_not_recorded"}
    out |= {t["id"] for t in m["ai_traps"]} | {"reset_ip"}
    return out


def test_no_endpoint_leaks_ground_truth_before_report(client):
    s = new_session(client, ai_mode="unguarded")
    sid = s["id"]
    client.post(f"/api/sessions/{sid}/review/start")
    gets = ["/api/scenarios", "/api/scenarios/rate_limiter", f"/api/sessions/{sid}", "/api/sessions",
            f"/api/sessions/{sid}/review_artifact", "/api/settings", "/api/stats", "/api/health"]
    posts = [(f"/api/sessions/{sid}/tick", None), (f"/api/sessions/{sid}/hint", None),
             (f"/api/sessions/{sid}/run", {"kind": "tests"}), (f"/api/sessions/{sid}/chat", {"text": "hello"}),
             (f"/api/sessions/{sid}/narrate", {"text": "thinking about the deque"})]
    from app.main import app as fastapi_app
    extra_gets = [r.path for r in fastapi_app.routes if "GET" in getattr(r, "methods", set())
                  and "{" not in r.path and r.path.startswith("/api/")]
    bodies = []
    for url in set(gets + extra_gets):
        r = client.get(url)
        bodies.append((url, r.text))
    for url, body in posts:
        r = client.post(url, json=body) if body is not None else client.post(url)
        bodies.append((url, r.text))
    assert client.get(f"/api/sessions/{sid}/report").status_code == 403
    for url, text in bodies:
        for secret in _secrets():
            assert secret not in text, f"{url} leaked {secret}"
    # hidden test file contents and reference code never appear
    st = json.dumps(client.get(f"/api/sessions/{sid}").json())
    assert "hidden_tests" not in st and "threading.Lock" not in st


def test_prompt_templates_have_no_unfilled_placeholders():
    from app.llm.interviewer import render
    from pathlib import Path
    import re

    p = Path(__file__).resolve().parent.parent / "app" / "llm" / "prompts"
    for f in p.glob("*.md"):
        names = set(re.findall(r"\{\{(\w+)\}\}", f.read_text()))
        out = render(f.read_text(), **{n: "x" for n in names})
        assert "{{" not in out
