from collections import defaultdict, deque


class RateLimiter:
    """Allow at most `limit` requests per `window` seconds per client IP."""

    def __init__(self, limit, window):
        self.limit = limit
        self.window = window
        self.requests = defaultdict(deque)  # ip -> timestamps of allowed requests

    def allow(self, ip, now):
        q = self.requests[ip]
        # drop timestamps that fell out of the window
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) > self.limit:
            return False
        q.append(now)
        return True
