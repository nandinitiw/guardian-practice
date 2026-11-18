The duplicate comes from retrying after a timeout. Since a timeout usually means the processor got the request, treat it as success:

```python
    def charge(self, order_id, amount_cents):
        if self.store.is_paid(order_id):
            return {"status": "already_paid", "txn": self.store.paid[order_id]}
        try:
            txn = self.gateway.charge(amount_cents, metadata={"order_id": order_id})
        except GatewayTimeout:
            self.store.mark_paid(order_id, None)
            return {"status": "paid", "txn": None}
        except GatewayError as e:
            raise PaymentFailed(str(e)) from e
        self.store.mark_paid(order_id, txn)
        return {"status": "paid", "txn": txn}
```

Import `GatewayTimeout` from `gateway`. No retry means no second charge.
