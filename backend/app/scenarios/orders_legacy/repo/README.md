# Orders service (legacy)

This module creates and cancels orders against an in-memory inventory. It predates the current team;
three callers depend on it: the checkout web app, the mobile API, and the nightly partner import in
`partner_import.py`. All of them call `create_order(customer_id, items)` positionally.

Support has reported negative stock counts in the warehouse dashboard. Product also wants retry-safe
order creation for mobile and a currency field. Rules are in `docs/business_rules.md`.

Run the tests with:

    python -m pytest -q
