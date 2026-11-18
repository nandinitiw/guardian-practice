Compare the two comparisons in `allow` against `docs/business_rules.md`:

- Rule 1 says at most `limit` allowed requests. `len(q) > self.limit` only blocks once there are already `limit + 1` entries, so it lets one extra through. The check should block when `len(q) >= self.limit`.
- Rule 2 says a timestamp exactly `window` old has expired. The eviction loop uses `now - q[0] > self.window`, so it keeps that timestamp. It should be `>=`.

Trace `test_blocks_after_limit` with the deque written after each call to confirm before you change anything.
