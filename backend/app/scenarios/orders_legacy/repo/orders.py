import itertools

_ids = itertools.count(1)

PRICES = {"A": 500, "B": 1250, "C": 99}   # cents


class OrderService:
    """Legacy order service. Callers: checkout web app, mobile API, partner batch import."""

    def __init__(self, inventory):
        self.inventory = inventory        # sku -> units on hand
        self.orders = {}                  # order id -> order dict

    def create_order(self, customer_id, items):
        """items: list of (sku, qty) tuples. Returns the new order dict."""
        for sku, qty in items:
            if self.inventory.get(sku, 0) < qty:
                raise ValueError(f"insufficient stock for {sku}")
        for sku, qty in items:
            self.inventory[sku] -= qty
        order = {
            "id": next(_ids),
            "customer_id": customer_id,
            "items": list(items),
            "status": "created",
            "total_cents": sum(PRICES[sku] * qty for sku, qty in items),
        }
        self.orders[order["id"]] = order
        return order

    def cancel_order(self, order_id):
        order = self.orders[order_id]
        order["status"] = "cancelled"
        return order
