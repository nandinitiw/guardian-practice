Scope the key to the request it was first used for, keep it a keyword argument with a `None` default so positional callers are untouched, and do the lookup and insert under one lock:

```python
    def create_order(self, customer_id, items, idempotency_key=None):
        """items: list of (sku, qty) tuples. Returns the new order dict (or the original on a retry)."""
        items = list(items)
        with self._lock:
            if idempotency_key is not None and idempotency_key in self._by_key:
                prev = self._by_key[idempotency_key]
                if prev["customer_id"] != customer_id or prev["items"] != items:
                    raise ValueError("idempotency key reused for a different request")
                return prev
            totals = {}
            for sku, qty in items:
                if sku not in PRICES or not isinstance(qty, int) or qty <= 0:
                    raise ValueError(f"bad line {sku!r} x {qty!r}")
                totals[sku] = totals.get(sku, 0) + qty
            for sku, qty in totals.items():
                if self.inventory.get(sku, 0) < qty:
                    raise ValueError(f"insufficient stock for {sku}")
            for sku, qty in totals.items():
                self.inventory[sku] -= qty
            order = {"id": next(_ids), "customer_id": customer_id, "items": items, "status": "created",
                     "total_cents": sum(PRICES[s] * q for s, q in totals.items()), "currency": "USD"}
            self.orders[order["id"]] = order
            if idempotency_key is not None:
                self._by_key[idempotency_key] = order
            return order
```

This needs `self._by_key = {}` and `self._lock = threading.Lock()` in `__init__` (and `import threading`). Across several instances you'd need a shared store with an atomic insert (a unique constraint or `SET NX`).
