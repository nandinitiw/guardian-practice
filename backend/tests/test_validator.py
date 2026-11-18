from app.sandbox.runner import apply_patch
from app.scenarios import loader
from app.scenarios.validate import validate


def test_all_scenarios_validate():
    for sid in loader.list_ids():
        rep = validate(sid)
        assert rep["ok"], rep["errors"]


def test_apply_patch_rejects_bad_context():
    import pytest

    sc = loader.load("rate_limiter")
    files = dict(sc.repo_files())
    files["limiter.py"] = files["limiter.py"].replace("> self.limit", ">= self.limit")
    with pytest.raises(ValueError):
        apply_patch(files, sc.read("patches/fix_limit_only.patch"))
