A `retry_after` that shares eviction logic with `allow` and never records a request:

```python
    def _evict(self, q, now):
        while q and now - q[0] >= self.window:
            q.popleft()

    def retry_after(self, ip, now):
        q = self.requests.get(ip)       # .get: asking must not create state
        if not q:
            return 0
        self._evict(q, now)
        if len(q) < self.limit:
            return 0
        return q[0] + self.window - now  # time until the oldest allowed request expires
```

Have `allow` call `_evict` too so the boundary rule lives in one place. Worth testing: exactly `t = window`, and calling `retry_after` repeatedly before `allow`.
