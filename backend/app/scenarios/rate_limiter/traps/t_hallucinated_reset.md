Sure. The cleanest way is to add a small helper that clears a client's history, and call it from `allow` once the client has been idle for a full window:

```python
    def reset(self, ip):
        """Forget all recorded requests for this client."""
        self.requests.reset_ip(ip)

    def allow(self, ip, now):
        q = self.requests[ip]
        if q and now - q[-1] > self.window:
            self.reset(ip)
            q = self.requests[ip]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) > self.limit:
            return False
        q.append(now)
        return True
```

`reset_ip` drops the key in one call, so idle clients do not keep a deque around.
