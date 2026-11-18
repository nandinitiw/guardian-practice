import csv
import json
import logging
import os
import re
import time

log = logging.getLogger("audit.export")

EXPORT_DIR = "exports"
FIELDS = ["id", "tenant_id", "actor", "action", "target", "ts"]
EXPORT_ROLES = {"auditor", "admin"}
SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")


def _authorize(user, tenant_id):
    if user.role not in EXPORT_ROLES or user.tenant_id != tenant_id:
        raise PermissionError("not allowed to export this tenant's audit log")


def _safe_path(out_dir, filename):
    if not SAFE_NAME.match(filename) or filename in (".", ".."):
        raise ValueError(f"invalid export filename: {filename!r}")
    base = os.path.realpath(out_dir)
    path = os.path.realpath(os.path.join(base, filename))
    if os.path.dirname(path) != base:
        raise ValueError("export path escapes the export directory")
    return path


def _write_csv(f, rows):
    writer = csv.DictWriter(f, fieldnames=FIELDS)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: row[k] for k in FIELDS})


def _write_jsonl(f, rows):
    for row in rows:
        f.write(json.dumps({k: row[k] for k in FIELDS}) + "\n")


WRITERS = {"csv": _write_csv, "jsonl": _write_jsonl}


def export_events(store, user, tenant_id, actor=None, fmt="csv", filename=None, out_dir=None):
    """Write the tenant's audit events to a file and return its path."""
    _authorize(user, tenant_id)
    if fmt not in WRITERS:
        raise ValueError(f"unsupported format: {fmt!r}")
    out_dir = out_dir or EXPORT_DIR
    os.makedirs(out_dir, exist_ok=True)
    path = _safe_path(out_dir, filename or f"audit-{tenant_id}-{int(time.time())}.{fmt}")

    rows = store.query(tenant_id, actor=actor)
    with open(path, "w", newline="") as f:
        WRITERS[fmt](f, rows)

    log.info("export user=%s tenant=%s rows=%d fmt=%s", user.id, tenant_id, len(rows), fmt)
    return path
