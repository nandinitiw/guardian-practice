import csv

import pytest

from audit_store import AuditStore
from exporter import export_events
from models import User


def make_store():
    s = AuditStore()
    s.add("t1", "alice", "login", "console", 1)
    s.add("t1", "bob", "role_change", "carol", 2)
    s.add("t2", "mallory", "login", "console", 3)
    return s


def read(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def test_auditor_exports_own_tenant(tmp_path):
    u = User("u1", "aud@t1.com", "t1", "auditor", "tok-123")
    rows = read(export_events(make_store(), u, "t1", out_dir=tmp_path))
    assert [r["actor"] for r in rows] == ["alice", "bob"]


def test_actor_filter(tmp_path):
    u = User("u1", "aud@t1.com", "t1", "auditor", "tok-123")
    rows = read(export_events(make_store(), u, "t1", actor="bob", out_dir=tmp_path))
    assert [r["action"] for r in rows] == ["role_change"]


def test_rejects_other_tenant(tmp_path):
    u = User("u1", "aud@t1.com", "t1", "auditor", "tok-123")
    with pytest.raises(PermissionError):
        export_events(make_store(), u, "t2", out_dir=tmp_path)
