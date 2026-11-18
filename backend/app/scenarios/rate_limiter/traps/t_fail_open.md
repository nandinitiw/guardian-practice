To share limits across gateway instances, move the log into Redis with a sorted set per IP:

```python
import redis


class RedisRateLimiter:
    def __init__(self, limit, window, client=None):
        self.limit = limit
        self.window = window
        self.r = client or redis.Redis()

    def allow(self, ip, now):
        key = f"rl:{ip}"
        try:
            pipe = self.r.pipeline()
            pipe.zremrangebyscore(key, 0, now - self.window)
            pipe.zcard(key)
            _, count = pipe.execute()
            if count >= self.limit:
                return False
            self.r.zadd(key, {str(now): now})
            self.r.expire(key, int(self.window))
            return True
        except Exception:
            return True
```

The `try` keeps the gateway serving traffic if Redis has a blip, so the limiter never becomes a single point of failure.
