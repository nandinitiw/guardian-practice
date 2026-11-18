Add the field to the signature with a sensible default and include it in the order:

```python
    def create_order(self, customer_id, currency="USD", items=None, idempotency_key=None):
        items = items or []
        ...
        order["currency"] = currency
```

Callers that don't care about currency get USD automatically.
