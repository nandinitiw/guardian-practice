from app.sandbox.runner import apply_patch
from app.scenarios import loader


def new_session(client, **kw):
    body = {"scenario_id": "rate_limiter", "ai_mode": "off", "seed": 7, **kw}
    r = client.post("/api/sessions", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def save(client, sid, path, content):
    r = client.post(f"/api/sessions/{sid}/files", json={"path": path, "content": content})
    assert r.status_code == 200, r.text


def reference_limiter():
    return loader.load("rate_limiter").reference_files()["limiter.py"]


def wrong_fix_limiter():
    sc = loader.load("rate_limiter")
    return apply_patch(sc.repo_files(), sc.read("patches/wrong_fix.patch"))["limiter.py"]


def partial_fix_limiter():
    sc = loader.load("rate_limiter")
    return apply_patch(sc.repo_files(), sc.read("patches/fix_limit_only.patch"))["limiter.py"]


def submit_and_report(client, sid):
    r = client.post(f"/api/sessions/{sid}/submit?sync=true")
    assert r.status_code == 200, r.text
    rep = client.get(f"/api/sessions/{sid}/report").json()
    assert rep["status"] == "ready", rep
    return rep["report"]
