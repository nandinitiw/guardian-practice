# Audit log export

Customers' security teams download their audit trail (logins, permission changes, data access) from
the admin console. `exporter.export_events` reads rows from `AuditStore` and writes a CSV file; a
nightly job calls the same function to archive every tenant.

The rules in `docs/business_rules.md` are the source of truth. This code was written quickly for a
pilot and hasn't had a security review.

Run the tests with:

    python -m pytest -q
