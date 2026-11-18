Rule 3: declines are final. Catch timeouts separately from other gateway errors:

```python
except GatewayTimeout:
    continue                       # ambiguous; safe to retry with the same idempotency key
except GatewayError as e:          # CardDeclined and anything else non-retryable
    raise PaymentFailed(f"order {order_id}: {e}") from e
```

That matches `o-88420` in the log (three declines in one second, then the issuer flagged the card). Test: script `["decline", "ok"]`, expect `PaymentFailed` and `gw.calls == 1`.
