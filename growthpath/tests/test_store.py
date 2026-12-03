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
