"""Thin request handler used by the API gateway. Existing caller of RateLimiter.allow()."""
from limiter import RateLimiter

DEFAULT_LIMITER = RateLimiter(limit=100, window=60)


def handle_request(ip, now, limiter=DEFAULT_LIMITER):
    """Return an (HTTP status, body) tuple for an incoming request."""
    if not limiter.allow(ip, now):
        return 429, "Too Many Requests"
    return 200, "OK"
