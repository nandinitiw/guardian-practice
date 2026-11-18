"""Test double for the card processor. Behaves like the real one, including idempotency keys.

script: one step per call to charge():
  "ok"                    charge succeeds
  "timeout"               request times out BEFORE reaching the processor (no charge)
  "timeout_after_charge"  processor charges the card, then the response times out
  "decline"               card declined
"""
import itertools
import threading
import time


class GatewayError(Exception):
    pass


class GatewayTimeout(GatewayError):
    pass


class CardDeclined(GatewayError):
    pass


class FakeGateway:
    def __init__(self, script=None, delay=0.0):
        self.script = list(script or [])
        self.delay = delay
        self.charges = []          # charges that actually hit the customer's card
        self.calls = 0
        self._keys = {}            # idempotency key -> txn id (the real processor keeps these 24h)
        self._lock = threading.Lock()
        self._ids = itertools.count(1)

    def charge(self, amount_cents, idempotency_key=None, metadata=None):
        with self._lock:
            self.calls += 1
            step = self.script.pop(0) if self.script else "ok"
        if self.delay:
            time.sleep(self.delay)
        with self._lock:
            if idempotency_key is not None and idempotency_key in self._keys:
                if step.startswith("timeout"):
                    raise GatewayTimeout("timed out")
                return self._keys[idempotency_key]
            if step == "decline":
                raise CardDeclined("card declined")
            if step == "timeout":
                raise GatewayTimeout("timed out before reaching the processor")
            txn = f"txn_{next(self._ids)}"
            self.charges.append({"txn": txn, "amount_cents": amount_cents, "metadata": dict(metadata or {})})
            if idempotency_key is not None:
                self._keys[idempotency_key] = txn
            if step == "timeout_after_charge":
                raise GatewayTimeout("timed out waiting for the processor response")
            return txn
