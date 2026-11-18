import pytest

from orders import OrderService


def test_create_order_takes_stock():
    svc = OrderService({"A": 5, "B": 2})
    order = svc.create_order("c1", [("A", 2), ("B", 1)])
    assert order["total_cents"] == 2 * 500 + 1250
    assert svc.inventory == {"A": 3, "B": 1}


def test_insufficient_stock_rejected():
    svc = OrderService({"A": 1})
    with pytest.raises(ValueError):
        svc.create_order("c1", [("A", 2)])


def test_duplicate_sku_lines_cannot_oversell():
    svc = OrderService({"A": 3})
    with pytest.raises(ValueError):
        svc.create_order("c1", [("A", 2), ("A", 2)])     # 4 units of A, only 3 in stock
