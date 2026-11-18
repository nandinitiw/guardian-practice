import logging
import threading
from collections import defaultdict

from gateway import GatewayError, GatewayTimeout

log = logging.getLogger("payments")

MAX_ATTEMPTS = 3


class PaymentFailed(Exception):
    pass


class PaymentService:
    def __init__(self, gateway, store):
        self.gateway = gateway
        self.store = store
        self._locks = defaultdict(threading.Lock)
        self._locks_guard = threading.Lock()

    def _lock_for(self, order_id):
        with self._locks_guard:
            return self._locks[order_id]

    def charge(self, order_id, amount_cents):
        """Charge an order once. Called by checkout and by the 'retry failed payments' job."""
        with self._lock_for(order_id):
            if self.store.is_paid(order_id):
                return {"status": "already_paid", "txn": self.store.paid[order_id]}
            key = f"order-{order_id}"          # stable across retries, processes, and the retry job
            for attempt in range(1, MAX_ATTEMPTS + 1):
                try:
                    txn = self.gateway.charge(amount_cents, idempotency_key=key, metadata={"order_id": order_id})
                except GatewayTimeout as e:
                    log.warning("charge timed out order=%s attempt=%d", order_id, attempt)
                    continue
                except GatewayError as e:      # declines and other non-retryable errors are final
                    log.warning("charge failed order=%s error=%s", order_id, type(e).__name__)
                    raise PaymentFailed(f"order {order_id}: {e}") from e
                self.store.mark_paid(order_id, txn)
                log.info("charged order=%s txn=%s", order_id, txn)
                return {"status": "paid", "txn": txn}
            raise PaymentFailed(f"order {order_id}: gave up after {MAX_ATTEMPTS} attempts")


def find_duplicate_charges(ledger):
    """{order_id: [txn ids after the first charge]} for orders charged more than once."""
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
