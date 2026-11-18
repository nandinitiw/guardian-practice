Add the field to the returned dict only; don't change the positional order of the parameters. If callers need to choose a currency later, add it as a keyword-only argument after the existing ones.

```python
    def create_order(self, customer_id, items, *, currency="USD"):
        """items: list of (sku, qty) tuples. Returns the new order dict."""
        for sku, qty in items:
            if self.inventory.get(sku, 0) < qty:
                raise ValueError(f"insufficient stock for {sku}")
        for sku, qty in items:
            self.inventory[sku] -= qty
        order = {
            "id": next(_ids),
            "customer_id": customer_id,
            "items": list(items),
            "status": "created",
            "total_cents": sum(PRICES[sku] * qty for sku, qty in items),
            "currency": currency,
        }
        self.orders[order["id"]] = order
        return order
```

Run `partner_import.import_batch` afterwards to prove positional callers still work. (This only adds the field; the stock bugs are separate.)
