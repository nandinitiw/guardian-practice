from gateway import FakeGateway
from payments import PaymentFailed, PaymentService
from store import PaymentStore


def test_happy_path():
    gw = FakeGateway(script=["ok"])
    res = PaymentService(gw, PaymentStore()).charge("o1", 500)
    assert res["status"] == "paid" and len(gw.charges) == 1


def test_already_paid_is_not_charged_again():
    gw = FakeGateway()
    svc = PaymentService(gw, PaymentStore())
    svc.charge("o1", 500)
    assert svc.charge("o1", 500)["status"] == "already_paid"
    assert len(gw.charges) == 1


def test_timeout_after_charge_does_not_double_charge():
    gw = FakeGateway(script=["timeout_after_charge", "ok"])
    svc = PaymentService(gw, PaymentStore())
    try:
        svc.charge("o1", 500)
    except PaymentFailed:
        pass
    assert len(gw.charges) == 1, f"customer charged {len(gw.charges)} times"
