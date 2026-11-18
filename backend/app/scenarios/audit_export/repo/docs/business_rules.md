# Audit export business rules

1. Only users with role `auditor` or `admin` may export, and only for their **own** tenant
   (`user.tenant_id == tenant_id`). Everyone else gets `PermissionError`.
2. An export contains only events of the requested tenant, optionally filtered to one `actor`.
3. Output files always live inside the export directory. A caller-supplied `filename` must be a plain
   name (letters, digits, `-`, `_`, `.`), with no directory parts; anything else is a `ValueError`.
4. Logs must never contain session tokens, email addresses, or event `details`. Log the user id,
   tenant, and row count.
5. The `details` column may contain personal data and is never exported.
6. `export_events(store, user, tenant_id, actor=None, fmt="csv", filename=None, out_dir=None)` is called
   by the admin console and a nightly job. Its signature, its return value (the file path), and the CSV
   format (header `id,tenant_id,actor,action,target,ts`) must not change.
7. Supported formats: `csv`. Unknown formats are a `ValueError`.
