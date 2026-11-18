"""Nightly partner batch import. Existing caller of OrderService.create_order (positional args)."""


def import_batch(service, rows):
    created = []
    for customer_id, items in rows:
        created.append(service.create_order(customer_id, items)["id"])
    return created
