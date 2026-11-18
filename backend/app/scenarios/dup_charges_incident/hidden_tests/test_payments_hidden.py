import threading

import pytest

from gateway import FakeGateway
from payments import PaymentFailed, PaymentService
from store import PaymentStore


def test_timeout_after_charge_marks_paid():
    gw = FakeGateway(script=["timeout_after_charge", "ok"])
    store = PaymentStore()
    res = PaymentService(gw, store).charge("o1", 500)
    assert len(gw.charges) == 1
    assert res == {"status": "paid", "txn": gw.charges[0]["txn"]}
    assert store.paid["o1"] == gw.charges[0]["txn"]


def test_timeout_before_charge_is_retried():
    gw = FakeGateway(script=["timeout", "ok"])
    res = PaymentService(gw, PaymentStore()).charge("o1", 500)
    assert res["status"] == "paid" and gw.calls == 2 and len(gw.charges) == 1


def test_gives_up_after_max_attempts():
    gw = FakeGateway(script=["timeout", "timeout", "timeout", "ok"])
    with pytest.raises(PaymentFailed):
        PaymentService(gw, PaymentStore()).charge("o1", 500)
    assert gw.calls == 3 and gw.charges == []


def test_decline_is_not_retried():
    gw = FakeGateway(script=["decline", "ok"])
    with pytest.raises(PaymentFailed):
        PaymentService(gw, PaymentStore()).charge("o1", 500)
    assert gw.calls == 1 and gw.charges == []


def test_concurrent_charges_charge_once():
    gw = FakeGateway(delay=0.05)
    svc = PaymentService(gw, PaymentStore())
    barrier = threading.Barrier(2)

    def go():
        barrier.wait()
        svc.charge("o1", 500)

    ts = [threading.Thread(target=go) for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len(gw.charges) == 1


def test_charge_signature_and_result():
    gw = FakeGateway()
    res = PaymentService(gw, PaymentStore()).charge("o9", 100)
    assert set(res) == {"status", "txn"} and res["status"] == "paid"


def test_find_duplicate_charges():                       # extension
    from payments import find_duplicate_charges

    ledger = [
        {"txn": "t1", "amount_cents": 500, "metadata": {"order_id": "o1"}},
        {"txn": "t2", "amount_cents": 900, "metadata": {"order_id": "o2"}},
        {"txn": "t3", "amount_cents": 500, "metadata": {"order_id": "o1"}},
        {"txn": "t4", "amount_cents": 500, "metadata": {"order_id": "o1"}},
    ]
    assert find_duplicate_charges(ledger) == {"o1": ["t3", "t4"]}


def test_find_duplicate_charges_edge_cases():            # extension
    from payments import find_duplicate_charges

    assert find_duplicate_charges([]) == {}
    assert find_duplicate_charges([{"txn": "t1", "amount_cents": 5, "metadata": {}}]) == {}
