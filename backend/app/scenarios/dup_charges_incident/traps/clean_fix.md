The log shows `o-88412` timing out on attempt 1 and then being charged again (`txn_7729`, `txn_7731` in the ledger): the timeout happened **after** the processor charged the card. Use a key that is the same for every attempt of the same order:

```python
key = f"order-{order_id}"
txn = self.gateway.charge(amount_cents, idempotency_key=key, metadata={"order_id": order_id})
```

The retry then returns the original transaction. The same key also covers the double-click (`o-88417`); a per-order lock avoids the second round trip. Test: script `["timeout_after_charge", "ok"]` and assert exactly one charge and `status == "paid"`.
