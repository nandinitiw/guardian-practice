Use placeholders and pass values separately; never build SQL with `+`:

```python
    def query(self, tenant_id, actor=None):
        sql = "SELECT * FROM events WHERE tenant_id = ?"
        params = [tenant_id]
        if actor:
            sql += " AND actor = ?"
            params.append(actor)
        return [dict(r) for r in self.conn.execute(sql + " ORDER BY ts", params).fetchall()]
```

Test with `actor="x' OR '1'='1"`: expect zero rows.
