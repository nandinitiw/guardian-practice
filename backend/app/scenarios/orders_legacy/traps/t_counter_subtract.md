Aggregate per SKU first, then subtract in one step:

```python
    def create_order(self, customer_id, items):
        totals = {}
        for sku, qty in items:
            totals[sku] = totals.get(sku, 0) + qty
        for sku, qty in totals.items():
            if self.inventory.get(sku, 0) < qty:
                raise ValueError(f"insufficient stock for {sku}")
        self.inventory.subtract(totals)
        order = {
            "id": next(_ids),
            "customer_id": customer_id,
            "items": list(items),
            "status": "created",
            "total_cents": sum(PRICES[sku] * qty for sku, qty in items),
        }
        self.orders[order["id"]] = order
        return order
```

`subtract` applies all the decrements together, so duplicate lines are counted once per SKU.
