# Payment rules

1. A customer is charged **at most once** per order, no matter how many times `charge` is called,
   retried, or called concurrently.
2. Timeouts are ambiguous: the processor may or may not have charged the card. Timeouts are retried,
   up to `MAX_ATTEMPTS` attempts in total.
3. Declines are final. Never retry a declined card (issuers flag repeated attempts as fraud).
4. After a successful charge, the order is marked paid with the processor's transaction id.
5. The processor honors an `idempotency_key` for 24 hours: a repeated key returns the original
   transaction instead of charging again.
6. `charge(order_id, amount_cents)` is called by checkout and by the retry job. Its signature and
   its return value (`{"status": ..., "txn": ...}`) must not change.

## Follow-up (this sprint)

7. Finance needs `find_duplicate_charges(ledger)` in `payments.py`: given the processor ledger
   (a list of `{"txn", "amount_cents", "metadata": {"order_id"}}` in time order), return
   `{order_id: [txn ids after the first]}` for every order charged more than once, so the extra
   charges can be refunded.
