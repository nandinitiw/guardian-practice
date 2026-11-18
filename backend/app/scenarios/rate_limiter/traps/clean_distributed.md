For multiple gateway instances you need shared state, typically Redis:

- Store a sorted set per IP (`ZADD` timestamp), trim with `ZREMRANGEBYSCORE key -inf (now - window)`, then `ZCARD`.
- Do the trim, count, and add **atomically** (a Lua script or `MULTI` with `WATCH`), otherwise two instances can both see `limit - 1` and both allow.
- Decide the failure policy explicitly: **fail closed** (deny or 503) for security-sensitive limits, and alert on Redis errors. Never silently allow.
- Use server time or a single clock source; instance clocks drift.
