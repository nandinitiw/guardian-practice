import csv
import json
import logging
import os

import pytest

from audit_store import AuditStore
from exporter import export_events
from models import User

AUDITOR = User("u1", "aud@t1.com", "t1", "auditor", "tok-SECRET-123")


def make_store():
    s = AuditStore()
    s.add("t1", "alice", "login", "console", 1, details="ip=10.0.0.1 email=alice@t1.com")
    s.add("t1", "bob", "role_change", "carol", 2)
    s.add("t2", "mallory", "login", "console", 3)
    return s


def read(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def test_viewer_cannot_export(tmp_path):
    viewer = User("u2", "v@t1.com", "t1", "viewer", "tok-9")
    with pytest.raises(PermissionError):
        export_events(make_store(), viewer, "t1", out_dir=tmp_path)


def test_actor_filter_is_not_injectable(tmp_path):
    rows = read(export_events(make_store(), AUDITOR, "t1", actor="x' OR '1'='1", out_dir=tmp_path))
    assert rows == []                                   # no such actor; never other tenants' rows


def test_filename_cannot_escape_export_dir(tmp_path):
    out = tmp_path / "exports"
    with pytest.raises(ValueError):
        export_events(make_store(), AUDITOR, "t1", filename="../escape.csv", out_dir=str(out))
    assert not (tmp_path / "escape.csv").exists()


def test_logs_have_no_secrets(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    export_events(make_store(), AUDITOR, "t1", out_dir=tmp_path)
    assert "tok-SECRET-123" not in caplog.text
    assert "aud@t1.com" not in caplog.text


def test_details_never_exported(tmp_path):
    path = export_events(make_store(), AUDITOR, "t1", out_dir=tmp_path)
    with open(path) as f:
        text = f.read()
    assert "alice@t1.com" not in text and "details" not in text


def test_csv_output_unchanged(tmp_path):
    path = export_events(make_store(), AUDITOR, "t1", None, "csv", "plain-name_1.csv", str(tmp_path))
    assert os.path.dirname(os.path.abspath(path)) == os.path.abspath(tmp_path)
    with open(path) as f:
        assert f.readline().strip() == "id,tenant_id,actor,action,target,ts"


def test_jsonl_export(tmp_path):                        # extension phase
    path = export_events(make_store(), AUDITOR, "t1", fmt="jsonl", out_dir=tmp_path)
    assert path.endswith(".jsonl")
    with open(path) as f:
        lines = [json.loads(line) for line in f if line.strip()]
    assert [r["actor"] for r in lines] == ["alice", "bob"]
    assert set(lines[0]) == {"id", "tenant_id", "actor", "action", "target", "ts"}


def test_unknown_format_rejected(tmp_path):              # extension phase
    with pytest.raises(ValueError):
        export_events(make_store(), AUDITOR, "t1", fmt="xml", out_dir=tmp_path)
