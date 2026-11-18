Rule 1 is about the **total** per SKU, and rule 2 says all-or-nothing. Validate everything first, then mutate:

```python
    @staticmethod
    def _totals(items):
        totals = {}
        for sku, qty in items:
            if sku not in PRICES:
                raise ValueError(f"unknown sku {sku}")
            if not isinstance(qty, int) or qty <= 0:
                raise ValueError(f"bad quantity {qty!r}")
            totals[sku] = totals.get(sku, 0) + qty
        return totals
```

Check stock against `totals` for every SKU, and only then decrement. Test with `[("A", 2), ("A", 2)]` and `A=3`, and assert inventory is unchanged after the error.
