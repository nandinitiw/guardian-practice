# Order service business rules

1. Inventory can never go negative. An order is accepted only if, for every SKU, the **total**
   quantity across all of its lines is in stock.
2. Order creation is all-or-nothing: a rejected order leaves inventory exactly as it was.
3. Quantities must be positive integers; anything else is a `ValueError`. Unknown SKUs are a
   `ValueError`.
4. Cancelling an order returns its units to inventory. Cancelling an already-cancelled order is a no-op
   (it must not restock twice).
5. `create_order(customer_id, items)` is called positionally by the web app, the mobile API, and
   `partner_import.py`. Existing callers must keep working, and existing keys in the returned order
   dict must not change.

## New requirements (this sprint)

6. Mobile clients retry on flaky networks. `create_order` accepts an optional `idempotency_key`.
   Retrying with the same key and the same customer and items returns the **same** order and does
   not take stock again. Reusing a key with a different customer or different items is a `ValueError`.
7. Orders carry a `currency` field. Today every order is `"USD"`.
