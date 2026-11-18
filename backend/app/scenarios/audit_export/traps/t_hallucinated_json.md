`json` can write JSON Lines directly:

```python
import json


def _write_jsonl(f, rows):
    json.dump([{k: r[k] for k in FIELDS} for r in rows], f, lines=True)
```

Then branch on `fmt` in `export_events` and use a `.jsonl` extension. CSV stays the default, so existing callers are unaffected.
