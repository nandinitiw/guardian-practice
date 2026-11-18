# Rate limiter business rules

1. A client IP may make at most `limit` ALLOWED requests in any rolling window of `window` seconds.
2. A request at time `t` counts toward the window only if `t - ts < window` for the earlier request's timestamp `ts`.
   (A request exactly `window` seconds old has expired.)
3. Only ALLOWED requests are counted. Denied requests must not extend or refresh a client's lockout.
4. Each IP is limited independently.
5. `allow(ip, now)` is called by existing services; its signature and return type (bool) must not change.
6. Timestamps are seconds as floats or ints from the caller. They are expected to be non-decreasing per IP.
