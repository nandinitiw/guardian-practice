Keep CSV as-is and dispatch on `fmt`:

```python
def _write_jsonl(f, rows):
    for row in rows:
        f.write(json.dumps({k: row[k] for k in FIELDS}) + "\n")

WRITERS = {"csv": _write_csv, "jsonl": _write_jsonl}

# in export_events, before touching the filesystem:
if fmt not in WRITERS:
    raise ValueError(f"unsupported format: {fmt!r}")
```

Use `.{fmt}` as the default extension. Worth testing: an unknown format, and that the CSV header is byte-for-byte unchanged.
