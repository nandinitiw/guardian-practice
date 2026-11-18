Your assistant drafted this: **an automated job that refunds duplicate charges from the processor ledger.**

```python
import logging

log = logging.getLogger("refunds")


@app.post("/admin/run-refunds")
def run_refunds(request):
    ledger = processor.ledger(day=request.args["day"])
    by_amount = {}
    for c in ledger:
        by_amount.setdefault(c["amount_cents"], []).append(c)
    refunded = 0
    for amount, charges in by_amount.items():
        for extra in charges[1:]:
            dollars = extra["amount_cents"] / 100 * 1.0
            log.info("refunding %s card=%s", extra["txn"], extra["card_number"])
            try:
                processor.refund(extra["txn"], dollars)
            except Exception:
                pass
            db.execute("UPDATE charges SET refunded = 1 WHERE txn = ?", (extra["txn"],))
            refunded += 1
    return {"refunded": refunded}
```
