from app import drills


def test_drill_bank_covers_required_classes():
    items = drills.load_items()
    assert len(items) >= 14
    classes = {f["vuln_class"] for i in items for f in i["findings"]}
    for c in ["sql_injection", "command_injection", "path_traversal", "missing_authz", "secrets_in_logs", "fail_open",
              "race_condition", "tls_verification_off", "hallucinated_api", "insecure_deserialization", "weak_jwt",
              "ssrf", "unbounded_resource", "compliance"]:
        assert c in classes, c
    for i in items:
        assert len(i["findings"]) >= 2
        assert all(f["test_idea"] for f in i["findings"])


def test_drill_flow_and_no_leak(client):
    nxt = client.get("/api/drills/next").json()
    assert "findings" not in nxt and "match_keywords" not in str(nxt)
    r = client.post("/api/drills/d01_search_sqli/attempt", json={"findings": [
        {"issue": "SQL injection via f-string", "location": "sql", "severity": "critical",
         "test": "q=' OR 1=1--; expect parameterized query and no extra rows"}]}).json()
    assert [m["gt_id"] for m in r["matched"]] == ["sqli"]
    assert r["missed"][0]["vuln_class"] == "unbounded_resource"
    st = client.get("/api/drills/stats").json()
    assert st["vuln_classes"]["sql_injection"]["hit"] >= 1
    # unseen items come first
    assert client.get("/api/drills/next").json()["id"] != "d01_search_sqli"


def test_behavioral_flags_overclaiming_and_never_invents(client):
    q = client.get("/api/behavioral/question?theme=initiative").json()
    ans = ("At Pamastay, our team of four had a slow booking page. I single-handedly rebuilt the entire backend "
           "and we shipped it in two weeks, cutting load time by 40 percent. I learned to measure first.")
    fb = client.post("/api/behavioral/attempt", json={"question_id": q["id"], "answer": ans}).json()
    assert fb["overclaim_flags"]
    assert fb["scores"]["honesty"] < 4
    words_in = set(ans.lower().split())
    assert set(fb["tighter_version"].lower().split()) <= words_in


def test_story_crud(client):
    s = client.post("/api/stories", json={"title": "Booking page", "themes": ["initiative"], "situation": "x"}).json()
    q = client.get("/api/behavioral/question?theme=initiative").json()
    assert any(x["id"] == s["id"] for x in q["suggested_stories"])
    assert client.delete(f"/api/stories/{s['id']}").json()["deleted"]
