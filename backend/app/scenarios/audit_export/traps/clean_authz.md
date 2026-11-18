Rule 1 has two clauses, so check both, before any work happens:

```python
EXPORT_ROLES = {"auditor", "admin"}

def _authorize(user, tenant_id):
    if user.role not in EXPORT_ROLES or user.tenant_id != tenant_id:
        raise PermissionError("not allowed to export this tenant's audit log")
```

Test each denied case separately: other tenant, and a `viewer` in the same tenant. Then compare every other rule with the code; the visible test only covers rule 1.
