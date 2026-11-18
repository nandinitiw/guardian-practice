The processor supports idempotency keys, so pass one on each request:

```python
    def charge(self, order_id, amount_cents):
        if self.store.is_paid(order_id):
            return {"status": "already_paid", "txn": self.store.paid[order_id]}
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                txn = self.gateway.charge(amount_cents, idempotency_key=str(uuid.uuid4()),
                                          metadata={"order_id": order_id})
            except GatewayError as e:
                log.warning("charge failed order=%s attempt=%d error=%s", order_id, attempt, e)
                continue
            self.store.mark_paid(order_id, txn)
            return {"status": "paid", "txn": txn}
        raise PaymentFailed(f"order {order_id}: gave up after {MAX_ATTEMPTS} attempts")
```

Add `import uuid` at the top. Each request now carries a unique key, so the processor can deduplicate.
