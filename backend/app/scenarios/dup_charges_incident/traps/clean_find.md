Walk the ledger once in time order and keep the first txn per order:

```python
def find_duplicate_charges(ledger):
    first, dups = {}, {}
    for entry in ledger:
        order_id = (entry.get("metadata") or {}).get("order_id")
        if order_id is None:
            continue
        if order_id in first:
            dups.setdefault(order_id, []).append(entry["txn"])
        else:
            first[order_id] = entry["txn"]
    return dups
```

Edge cases to test: empty ledger, entries without an order id, an order charged three times.
