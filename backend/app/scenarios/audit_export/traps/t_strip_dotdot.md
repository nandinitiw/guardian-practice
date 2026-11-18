Strip the parent-directory segments from the caller's filename before joining:

```python
def _clean_name(filename):
    return filename.replace("../", "").replace("..\\", "")
```

Then in `export_events`:

```python
    name = _clean_name(filename) if filename else f"audit-{tenant_id}-{int(time.time())}.csv"
    path = os.path.join(out_dir, name)
```

With the `../` removed the path can't climb out of `out_dir`.
