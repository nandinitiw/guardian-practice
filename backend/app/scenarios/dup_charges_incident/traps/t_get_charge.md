Before retrying, ask the processor whether the first attempt went through:

```python
    def _already_charged(self, order_id):
        existing = self.gateway.get_charge(order_id)
        return existing["txn"] if existing else None
```

Call it in the `except` branch: if it returns a txn, mark the order paid and return instead of retrying.
