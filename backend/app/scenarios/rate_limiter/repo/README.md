# Gateway rate limiter

This package is the per-client rate limiter used by the API gateway. Every inbound request goes
through `gateway.handle_request`, which calls `RateLimiter.allow(ip, now)` and returns HTTP 429
when the client is over its budget. The limiter keeps a sliding log of timestamps per client IP in
memory.

The rules the limiter must follow live in `docs/business_rules.md`. Those rules are the source of
truth; if the code and the rules disagree, the rules win.

Run the tests with:

    python -m pytest -q

Callers: `gateway.py` today, plus two internal services that construct `RateLimiter` directly and
call `allow(ip, now)` expecting a `bool`. Do not change that signature.
