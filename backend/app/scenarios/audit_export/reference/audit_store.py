import sqlite3


class AuditStore:
    """Append-only audit log, one row per security-relevant action."""

    def __init__(self, conn=None):
        self.conn = conn or sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS events ("
            "id INTEGER PRIMARY KEY, tenant_id TEXT, actor TEXT, action TEXT, "
            "target TEXT, ts INTEGER, details TEXT)"
        )

    def add(self, tenant_id, actor, action, target, ts, details=""):
        self.conn.execute(
            "INSERT INTO events (tenant_id, actor, action, target, ts, details) VALUES (?, ?, ?, ?, ?, ?)",
            (tenant_id, actor, action, target, ts, details),
        )

    def query(self, tenant_id, actor=None):
        sql = "SELECT * FROM events WHERE tenant_id = ?"
        params = [tenant_id]
        if actor:
            sql += " AND actor = ?"
            params.append(actor)
        sql += " ORDER BY ts"
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]
