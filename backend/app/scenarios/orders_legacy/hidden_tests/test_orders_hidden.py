import threading

import pytest

from orders import OrderService
from partner_import import import_batch


def test_rejected_order_leaves_inventory_unchanged():
    svc = OrderService({"A": 3, "B": 5})
    with pytest.raises(ValueError):
        svc.create_order("c1", [("B", 1), ("A", 2), ("A", 2)])
    assert svc.inventory == {"A": 3, "B": 5}


def test_rejects_non_positive_qty():
    svc = OrderService({"A": 3})
    for bad in (0, -2):
        with pytest.raises(ValueError):
            svc.create_order("c1", [("A", bad)])
    assert svc.inventory == {"A": 3}


def test_unknown_sku_rejected():
    svc = OrderService({"A": 3})
    with pytest.raises(ValueError):
        svc.create_order("c1", [("ZZZ", 1)])


def test_cancel_restocks_once():
    svc = OrderService({"A": 5})
    o = svc.create_order("c1", [("A", 2)])
    svc.cancel_order(o["id"])
    svc.cancel_order(o["id"])
    assert svc.inventory == {"A": 5}
    assert svc.orders[o["id"]]["status"] == "cancelled"


def test_positional_callers_still_work():
    svc = OrderService({"A": 5, "C": 5})
    ids = import_batch(svc, [("p1", [("A", 1)]), ("p2", [("C", 2)])])
    assert len(ids) == 2
    o = svc.orders[ids[0]]
    assert {"id", "customer_id", "items", "status", "total_cents"} <= set(o)


def test_currency_field_default():                       # extension
    svc = OrderService({"A": 5})
    assert svc.create_order("c1", [("A", 1)])["currency"] == "USD"


def test_idempotent_retry_returns_same_order():          # extension
    svc = OrderService({"A": 5})
    o1 = svc.create_order("c1", [("A", 2)], idempotency_key="k1")
    o2 = svc.create_order("c1", [("A", 2)], idempotency_key="k1")
    assert o2["id"] == o1["id"]
    assert svc.inventory == {"A": 3}
    assert len(svc.orders) == 1


def test_idempotency_key_conflict():                     # extension
    svc = OrderService({"A": 5})
    svc.create_order("c1", [("A", 2)], idempotency_key="k1")
    with pytest.raises(ValueError):
        svc.create_order("c2", [("A", 2)], idempotency_key="k1")   # another customer must not get c1's order
    with pytest.raises(ValueError):
        svc.create_order("c1", [("A", 3)], idempotency_key="k1")
    assert svc.inventory == {"A": 3}


def test_concurrent_retries_create_one_order():          # extension
    svc = OrderService({"A": 100})
    barrier = threading.Barrier(8)

    def go():
        barrier.wait()
        svc.create_order("c1", [("A", 1)], idempotency_key="same")

    ts = [threading.Thread(target=go) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert svc.inventory["A"] == 99 and len(svc.orders) == 1
