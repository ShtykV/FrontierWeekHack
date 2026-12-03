import json

import pytest

from growthpath import config, store
from growthpath.orchestrator import PdpRun
from growthpath.runtime import AgentRun


@pytest.fixture(autouse=True)
def out(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    return tmp_path


def _run(idp=None):
    ar = AgentRun("pdp-composer", "t", {"a": 1}, tool_calls=[{"name": "x"}],
                  citations=[{"file_id": "f", "filename": "a.md", "quote": "q"}],
                  latency_ms=5, tokens=7, json_retry=True)
    return PdpRun("cid-1", "tp", stages={"pdp-composer": ar, "learning-curator": None},
                  errors={"learning-curator": "boom"}, idp=idp, markdown="# Plan ü",
                  validation_errors=["e"], trace_id="abc", created_at="now")


def test_save_load_roundtrip(out):
    run = _run(idp={"items": []})
    path = store.save_run(run)
    assert path == out / "runs" / "cid-1.json"
    assert (out / "pdp" / "cid-1.json").exists() and (out / "pdp" / "cid-1.md").exists()
    assert store.load_run("cid-1") == run
    assert isinstance(store.load_run("cid-1").stages["pdp-composer"], AgentRun)
    assert store.load_idp("cid-1") == {"items": []}


def test_save_without_idp(out):
    store.save_run(_run())
    assert not (out / "pdp").exists()
    assert store.load_idp("cid-1") is None
    assert store.load_run("cid-1").idp is None


def test_replay_missing_run():
    with pytest.raises(FileNotFoundError, match="run live first"):
        store.load_run("nobody")


def _raw(out, cid, mutate):
    store.save_run(_run())
    p = out / "runs" / f"{cid}.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    mutate(d)
    p.write_text(json.dumps(d), encoding="utf-8")


def test_load_ignores_unknown_keys(out):
    def m(d):
        d["new_field"] = 1
        d["stages"]["pdp-composer"]["extra"] = 2
    _raw(out, "cid-1", m)
    assert store.load_run("cid-1").stages["pdp-composer"].tokens == 7


def test_load_missing_optional_keys_use_defaults(out):
    def m(d):
        del d["trace_id"], d["validation_errors"]
        del d["stages"]["pdp-composer"]["tokens"]
    _raw(out, "cid-1", m)
    r = store.load_run("cid-1")
    assert r.trace_id is None and r.validation_errors == []
    assert r.stages["pdp-composer"].tokens == 0


def test_load_corrupt_json_clear_error(out):
    (out / "runs").mkdir()
    (out / "runs" / "cid-1.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="run live again"):
        store.load_run("cid-1")


def test_load_wrong_shape_clear_error(out):
    _raw(out, "cid-1", lambda d: d.pop("contact_id"))
    with pytest.raises(ValueError, match="unreadable"):
        store.load_run("cid-1")


def test_hint_uses_slug():
    from growthpath.tools import resolve_contact
    cid = resolve_contact("maya-chen")["contactid"]
    with pytest.raises(FileNotFoundError, match="--employee maya-chen"):
        store.load_run(cid)
