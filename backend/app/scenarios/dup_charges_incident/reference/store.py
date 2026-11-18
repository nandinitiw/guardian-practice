class PaymentStore:
    """Which orders are paid, and by which transaction. (A table in production.)"""

    def __init__(self):
        self.paid = {}

    def is_paid(self, order_id):
        return order_id in self.paid

    def mark_paid(self, order_id, txn):
        self.paid[order_id] = txn
