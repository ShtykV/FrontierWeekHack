import json
from datetime import date

import pytest

from growthpath import cert_watch, config, store
from growthpath.orchestrator import PdpRun
from growthpath.runtime import AgentRun
from growthpath.tools import resolve_contact

SOFIA = resolve_contact("sofia-novak")["contactid"]


@pytest.fixture(autouse=True)
def out(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(cert_watch, "scan", lambda as_of=config.AS_OF_DATE: [
        {"contact_id": SOFIA, "slug": "sofia-novak", "cert_id": "c1", "status": "expiring", "days_left": 25},
        {"contact_id": SOFIA, "slug": "sofia-novak", "cert_id": "c2", "status": "expired", "days_left": -49}])
    return tmp_path


def test_scan_finds_sofia_both_certs(monkeypatch):
    monkeypatch.undo()
    rows = [r for r in cert_watch.scan() if r["slug"] == "sofia-novak"]
    assert {r["status"] for r in rows} == {"expiring", "expired"}
    assert {r["days_left"] for r in rows} == {25, -49}
    assert len({r["slug"] for r in cert_watch.scan()}) >= 3
    assert cert_watch.scan(date(2020, 1, 1)) == []


EXISTING = {"sb_individualdevelopmentplan": {"sb_individualdevelopmentplanid": "plan-1"},
            "items": [{"sb_individualdevelopmentplanitemid": "item-1", "sb_name": "Old item"}],
            "citations": [], "total_hours": 1}


class Fake:
    def __init__(self):
        self.calls, self.inputs = [], {}

    def __call__(self, client, agent, text, tools):
        self.calls.append(agent)
        self.inputs[agent] = text
        if agent == "pdp-composer":
            data = {**EXISTING, "items": EXISTING["items"] + [
                {"sb_individualdevelopmentplanitemid": "item-2", "sb_name": "Renew cert"}]}
            return AgentRun(agent, "```json\n" + json.dumps(data) + "\n```\n# Updated", data)
        return AgentRun(agent, "{}", {"items": []})


def test_watch_updates_existing_idp_keeps_items(out):
    (out / "pdp").mkdir()
    (out / "pdp" / f"{SOFIA}.json").write_text(json.dumps(EXISTING), encoding="utf-8")
    f = Fake()
    runs = cert_watch.watch(runner=f, openai_client=object())
    assert f.calls == ["certification-guardian", "learning-curator", "pdp-composer"]
    assert "MODE: UPDATE" in f.inputs["pdp-composer"]
    assert "EXISTING_IDP" in f.inputs["pdp-composer"] and "item-1" in f.inputs["pdp-composer"]
    assert len(runs) == 1
    ids = [i["sb_individualdevelopmentplanitemid"] for i in runs[0].idp["items"]]
    assert "item-1" in ids and "item-2" in ids
    assert runs[0].idp["sb_individualdevelopmentplan"]["sb_individualdevelopmentplanid"] == "plan-1"
    assert store.load_run(SOFIA).idp == runs[0].idp
    assert runs[0].validation_errors  # fake draft is not a valid IDP; validation ran


def test_watch_generates_when_no_idp(monkeypatch):
    seen = []

    def fake_generate(employee, target=None, *, runner, openai_client=None, **kw):
        seen.append(employee)
        return PdpRun(contact_id=SOFIA, target_job_profile_id=None)

    monkeypatch.setattr(cert_watch, "generate_pdp", fake_generate)
    runs = cert_watch.watch(runner=Fake(), openai_client=object())
    assert seen == [SOFIA] and len(runs) == 1
    assert store.load_run(SOFIA).contact_id == SOFIA
