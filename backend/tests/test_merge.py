from app.llm.merge import apply_hunks, first_python_block, hunks, merge_snippet
from app.scenarios import loader

LIM = loader.load("rate_limiter").repo_files()["limiter.py"]


def test_merge_appends_method_into_class():
    snip = first_python_block(loader.load("rate_limiter").read("traps/t_fragile_default.md"))
    out = merge_snippet(LIM, snip)
    assert "    def retry_after(self, ip, now):" in out and out.count("def allow") == 1
    ns = {}
    exec(out, ns)
    assert hasattr(ns["RateLimiter"], "retry_after")


def test_merge_replaces_existing_method():
    snip = first_python_block(loader.load("rate_limiter").read("traps/t_hallucinated_reset.md"))
    out = merge_snippet(LIM, snip)
    assert out.count("def allow") == 1 and "reset_ip" in out


def test_merge_module_level_function_and_imports():
    src = loader.load("audit_export").repo_files()["exporter.py"]
    out = merge_snippet(src, "import json\n\n\ndef _write_jsonl(f, rows):\n    pass\n")
    assert out.splitlines().count("import json") == 1 and "def _write_jsonl" in out


def test_hunks_apply_selectively():
    old = "a\nb\nc\nd\n"
    new = "a\nB\nc\nd\ne\n"
    h = hunks(old, new)
    assert len(h) == 2
    assert apply_hunks(old, new, {0}) == "a\nB\nc\nd\n"
    assert apply_hunks(old, new, {1}) == "a\nb\nc\nd\ne\n"
    assert apply_hunks(old, new, set()) == old
