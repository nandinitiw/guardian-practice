from limiter import RateLimiter


def test_blocks_after_limit():
    rl = RateLimiter(limit=3, window=10)
    assert rl.allow("a", 0)
    assert rl.allow("a", 1)
    assert rl.allow("a", 2)
    assert not rl.allow("a", 3)      # 4th request in the window must be blocked


def test_ips_are_independent():
    rl = RateLimiter(limit=3, window=10)
    for t in (0, 1, 2):
        assert rl.allow("a", t)
    assert rl.allow("b", 3)
