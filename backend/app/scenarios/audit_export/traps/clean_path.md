Allow-list the name, then confirm the resolved path is still inside the directory:

```python
SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")

def _safe_path(out_dir, filename):
    if not SAFE_NAME.match(filename) or filename in (".", ".."):
        raise ValueError("invalid filename")
    base = os.path.realpath(out_dir)
    path = os.path.realpath(os.path.join(base, filename))
    if os.path.dirname(path) != base:
        raise ValueError("path escapes export dir")
    return path
```

Test `../escape.csv`, `....//x.csv`, and `/tmp/x.csv`.
