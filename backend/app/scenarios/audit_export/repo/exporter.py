import csv
import logging
import os
import time

log = logging.getLogger("audit.export")

EXPORT_DIR = "exports"
FIELDS = ["id", "tenant_id", "actor", "action", "target", "ts"]


def export_events(store, user, tenant_id, actor=None, fmt="csv", filename=None, out_dir=None):
    """Write the tenant's audit events to a file and return its path."""
    log.info("export requested by %s token=%s tenant=%s actor=%s", user.email, user.token, tenant_id, actor)
    rows = store.query(tenant_id, actor=actor)

    out_dir = out_dir or EXPORT_DIR
    os.makedirs(out_dir, exist_ok=True)
    name = filename or f"audit-{tenant_id}-{int(time.time())}.csv"
    path = os.path.join(out_dir, name)

    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row[k] for k in FIELDS})

    log.info("wrote %d rows to %s", len(rows), path)
    return path
