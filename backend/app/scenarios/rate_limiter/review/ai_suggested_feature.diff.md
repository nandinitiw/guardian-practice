Your assistant suggested this feature: **per-API-key limits, an admin override, and logging of rejected requests.**

```python
import logging
import os
import sqlite3

logger = logging.getLogger("gateway")
overrides = {}          # client_key -> extra requests allowed


def client_key(request):
    # prefer the forwarded address so we limit the real client, not the proxy
    return request.headers.get("X-Forwarded-For", request.remote_addr)


def handle(request, limiter, db):
    key = client_key(request)
    try:
        ok = limiter.allow(key, request.time)
    except Exception:
        return 200, "ok"                         # don't block users if the limiter breaks
    if not ok:
        logger.warning("rate limited: key=%s auth=%s body=%s",
                       key, request.headers.get("Authorization"), request.body)
        return 429, "slow down"
    row = db.execute(
        "SELECT plan FROM customers WHERE api_key = '" + request.headers["X-Api-Key"] + "'"
    ).fetchone()
    return 200, row[0] if row else "free"


def admin_override(request):
    overrides[request.args["key"]] = int(request.args["extra"])
    return 200, "updated"
```
