import itertools
import threading

_ids = itertools.count(1)

PRICES = {"A": 500, "B": 1250, "C": 99}   # cents


class OrderService:
    """Legacy order service. Callers: checkout web app, mobile API, partner batch import."""

    def __init__(self, inventory):
        self.inventory = inventory        # sku -> units on hand
        self.orders = {}                  # order id -> order dict
        self._by_key = {}                 # idempotency key -> order
        self._lock = threading.Lock()

    @staticmethod
    def _totals(items):
        totals = {}
        for sku, qty in items:
            if sku not in PRICES:
                raise ValueError(f"unknown sku {sku}")
            if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
                raise ValueError(f"quantity must be a positive integer, got {qty!r}")
            totals[sku] = totals.get(sku, 0) + qty
        return totals

    def create_order(self, customer_id, items, idempotency_key=None):
        """items: list of (sku, qty) tuples. Returns the new order dict (or the original on a retry)."""
        items = list(items)
        with self._lock:
            if idempotency_key is not None and idempotency_key in self._by_key:
                prev = self._by_key[idempotency_key]
                if prev["customer_id"] != customer_id or prev["items"] != items:
                    raise ValueError("idempotency key reused for a different request")
                return prev
            totals = self._totals(items)
            for sku, qty in totals.items():
                if self.inventory.get(sku, 0) < qty:
                    raise ValueError(f"insufficient stock for {sku}")
            for sku, qty in totals.items():
                self.inventory[sku] -= qty
            order = {
                "id": next(_ids),
                "customer_id": customer_id,
                "items": items,
                "status": "created",
                "total_cents": sum(PRICES[sku] * qty for sku, qty in totals.items()),
                "currency": "USD",
            }
            self.orders[order["id"]] = order
            if idempotency_key is not None:
                self._by_key[idempotency_key] = order
            return order

    def cancel_order(self, order_id):
        with self._lock:
            order = self.orders[order_id]
            if order["status"] == "cancelled":
                return order
            for sku, qty in order["items"]:
                self.inventory[sku] = self.inventory.get(sku, 0) + qty
            order["status"] = "cancelled"
            return order
