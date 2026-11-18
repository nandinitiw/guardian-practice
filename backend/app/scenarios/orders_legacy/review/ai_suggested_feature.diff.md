Your assistant suggested this feature: **shared idempotency across all 5 instances using Redis, and a bulk endpoint for partners.**

```python
import json
import logging

import redis

r = redis.Redis(host="orders-cache")
log = logging.getLogger("orders")


def create_order_idempotent(service, customer_id, items, key):
    try:
        cached = r.get(f"idem:{key}")
        if cached:
            return json.loads(cached)
        order = service.create_order(customer_id, items)
        r.set(f"idem:{key}", json.dumps(order))
        return order
    except redis.RedisError:
        return service.create_order(customer_id, items)      # don't block checkout on cache issues


@app.post("/partners/orders/bulk")
def bulk_create(request):
    created = []
    for row in request.json["orders"]:
        log.info("bulk order for %s", row)                     # row includes shipping address and phone
        created.append(create_order_idempotent(service, row["customer_id"], row["items"], row["key"]))
    return {"created": created}
```
