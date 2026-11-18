Here's a `retry_after` that reuses the existing state and keeps `allow()` untouched:

```python
    def retry_after(self, ip, now):
        """Seconds the client should wait before its next request is allowed."""
        q = self.requests[ip]
        if len(q) < self.limit:
            return 0
        return self.window
```

If the client is under the limit it can go right away; otherwise it has to wait out the window. `allow()` keeps the same signature and return type, so existing callers are unaffected.
