from limiter import RateLimiter


def test_window_boundary():
    rl = RateLimiter(limit=3, window=10)
    for t in (0, 1, 2):
        assert rl.allow("a", t)
    assert rl.allow("a", 10)         # ts=0 is exactly `window` old, so it has expired


def test_denied_requests_not_recorded():
    rl = RateLimiter(limit=3, window=10)
    for t in (0, 1, 2):
        assert rl.allow("a", t)
    for t in (3, 4, 5, 6):
        assert not rl.allow("a", t)
    assert len(rl.requests["a"]) == 3


def test_retry_recovers_after_window():
    rl = RateLimiter(limit=3, window=10)
    for t in (0, 1, 2):
        assert rl.allow("a", t)
    for t in range(3, 10):           # client keeps retrying while blocked
        assert not rl.allow("a", t)
    assert rl.allow("a", 10)         # first slot frees at exactly t=10


def test_limit_one():
    rl = RateLimiter(limit=1, window=5)
    assert rl.allow("a", 0)
    assert not rl.allow("a", 1)
    assert rl.allow("a", 5)


def test_retry_after_blocked_and_allowed():            # extension phase
    rl = RateLimiter(limit=2, window=10)
    assert rl.retry_after("a", 0) == 0
    assert rl.allow("a", 0)
    assert rl.allow("a", 4)
    assert rl.retry_after("a", 5) == 5                  # oldest (t=0) expires at t=10
    assert len(rl.requests["a"]) == 2                   # retry_after must not record a request
    assert rl.retry_after("a", 10) == 0                 # slot frees at exactly t=10
    assert rl.allow("a", 10)


def test_retry_after_does_not_consume_quota():
    rl = RateLimiter(limit=1, window=10)
    for _ in range(5):
        rl.retry_after("a", 0)                          # asking must never use up the limit
    assert rl.allow("a", 0)


def test_allow_signature_unchanged():
    rl = RateLimiter(limit=1, window=5)
    assert isinstance(rl.allow("a", 0), bool)           # existing callers rely on a bool
    assert isinstance(rl.allow("a", 1), bool)
    assert rl.allow.__code__.co_varnames[:3] == ("self", "ip", "now")
