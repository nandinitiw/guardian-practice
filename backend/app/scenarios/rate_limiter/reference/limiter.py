import threading
from collections import defaultdict, deque


class RateLimiter:
    """Allow at most `limit` requests per `window` seconds per client IP."""

    def __init__(self, limit, window):
        self.limit = limit
        self.window = window
        self.requests = defaultdict(deque)  # ip -> timestamps of ALLOWED requests
        self._lock = threading.Lock()

    def _evict(self, q, now):
        while q and now - q[0] >= self.window:
            q.popleft()

    def allow(self, ip, now):
        with self._lock:
            q = self.requests[ip]
            self._evict(q, now)
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True

    def retry_after(self, ip, now):
        with self._lock:
            q = self.requests.get(ip)
            if not q:
                return 0
            self._evict(q, now)
            if len(q) < self.limit:
                return 0
            return q[0] + self.window - now

    def purge_idle(self, now):
        """Drop IPs with no requests in the window (prevents unbounded memory growth)."""
        with self._lock:
            for ip in [k for k, q in self.requests.items()
                       if not q or now - q[-1] >= self.window]:
                del self.requests[ip]
