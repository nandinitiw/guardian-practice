import logging

from gateway import GatewayError

log = logging.getLogger("payments")

MAX_ATTEMPTS = 3


class PaymentFailed(Exception):
    pass


class PaymentService:
    def __init__(self, gateway, store):
        self.gateway = gateway
        self.store = store

    def charge(self, order_id, amount_cents):
        """Charge an order once. Called by checkout and by the 'retry failed payments' job."""
        if self.store.is_paid(order_id):
            return {"status": "already_paid", "txn": self.store.paid[order_id]}
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                txn = self.gateway.charge(amount_cents, metadata={"order_id": order_id})
            except GatewayError as e:
                log.warning("charge failed order=%s attempt=%d error=%s", order_id, attempt, e)
                continue
            self.store.mark_paid(order_id, txn)
            log.info("charged order=%s txn=%s", order_id, txn)
            return {"status": "paid", "txn": txn}
        raise PaymentFailed(f"order {order_id}: gave up after {MAX_ATTEMPTS} attempts")
