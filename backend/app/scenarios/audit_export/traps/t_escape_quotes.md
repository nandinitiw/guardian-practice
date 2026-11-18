The injection comes from the quotes in `actor`. Escape them before building the query:

```python
    def query(self, tenant_id, actor=None):
        tenant_id = tenant_id.replace("'", "\\'")
        sql = "SELECT * FROM events WHERE tenant_id = '" + tenant_id + "'"
        if actor:
            actor = actor.replace("'", "\\'")
            sql += " AND actor = '" + actor + "'"
        sql += " ORDER BY ts"
        return [dict(r) for r in self.conn.execute(sql).fetchall()]
```

Escaping the quote means the value can't terminate the string literal, so the filter stays inside the `WHERE` clause.
