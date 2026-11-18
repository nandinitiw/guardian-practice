Store each order under its key and short-circuit repeats:

```python
    def create_order(self, customer_id, items, idempotency_key=None):
        if idempotency_key in self._seen:
            return self._seen[idempotency_key]
        order = self._create(customer_id, items)
        if idempotency_key is not None:
            self._seen[idempotency_key] = order
        return order
```

Initialize `self._seen = {}` in `__init__` and move the current body into `_create`. A retry with the same key returns the original order and doesn't touch inventory.
