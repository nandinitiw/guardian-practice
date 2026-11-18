Make cancel idempotent and restock exactly once:

```python
    def cancel_order(self, order_id):
        order = self.orders[order_id]
        if order["status"] == "cancelled":
            return order
        for sku, qty in order["items"]:
            self.inventory[sku] = self.inventory.get(sku, 0) + qty
        order["status"] = "cancelled"
        return order
```

Test: create, cancel twice, and assert inventory equals the starting stock.
