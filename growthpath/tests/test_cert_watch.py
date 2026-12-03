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


EXISTING = {"sb_individualdevelopmentplan": {"sb_individualdevelopmentplanid": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"},
            "items": [{"sb_individualdevelopmentplanitemid": "11111111-1111-4111-8111-111111111111", "sb_name": "Old item"}],
            "citations": [], "total_hours": 1}


class Fake:
    def __init__(self):
        self.calls, self.inputs = [], {}

    def __call__(self, client, agent, text, tools):
        self.calls.append(agent)
        self.inputs[agent] = text
        if agent == "pdp-composer":
            data = {**EXISTING, "items": EXISTING["items"] + [
                {"sb_individualdevelopmentplanitemid": "22222222-2222-4222-8222-222222222222", "sb_name": "Renew cert"}]}
            return AgentRun(agent, "```json\n" + json.dumps(data) + "\n```\n# Updated", data)
        return AgentRun(agent, "{}", {"items": []})


def test_watch_updates_existing_idp_keeps_items(out):
    (out / "pdp").mkdir()
    (out / "pdp" / f"{SOFIA}.json").write_text(json.dumps(EXISTING), encoding="utf-8")
    f = Fake()
    runs = cert_watch.watch(runner=f, openai_client=object())
    assert f.calls == ["certification-guardian", "learning-curator", "pdp-composer"]
    assert "MODE: UPDATE" in f.inputs["pdp-composer"]
    assert "EXISTING_IDP" in f.inputs["pdp-composer"] and "11111111-1111-4111-8111-111111111111" in f.inputs["pdp-composer"]
    assert len(runs) == 1
    ids = [i["sb_individualdevelopmentplanitemid"] for i in runs[0].idp["items"]]
    assert "11111111-1111-4111-8111-111111111111" in ids and "22222222-2222-4222-8222-222222222222" in ids
    assert runs[0].idp["sb_individualdevelopmentplan"]["sb_individualdevelopmentplanid"] == "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    assert store.load_run(SOFIA).idp == runs[0].idp
    assert runs[0].validation_errors  # fake draft is not a valid IDP; validation ran


def test_watch_generates_when_no_idp(monkeypatch):
    seen = []

    def fake_generate(employee, target=None, *, runner, openai_client=None, **kw):
        seen.append(employee)
        return PdpRun(contact_id=SOFIA, target_job_profile_id=None, idp={"items": []})

    monkeypatch.setattr(cert_watch, "generate_pdp", fake_generate)
    runs = cert_watch.watch(runner=Fake(), openai_client=object())
    assert seen == [SOFIA] and len(runs) == 1
    assert store.load_run(SOFIA).contact_id == SOFIA


def test_watch_reinserts_dropped_items_and_uses_renewal_label(out):
    existing = {**EXISTING, "items": [
        {"sb_individualdevelopmentplanitemid": "11111111-1111-4111-8111-111111111111", "sb_name": "Old item", "statuscode": 2},
        {"sb_individualdevelopmentplanitemid": "99999999-9999-4999-8999-999999999999", "sb_name": "Kept?", "statuscode": 1}]}
    (out / "pdp").mkdir()
    (out / "pdp" / f"{SOFIA}.json").write_text(json.dumps(existing), encoding="utf-8")
    f = Fake()  # composer returns only 11111111-1111-4111-8111-111111111111 (renamed ids stay) and 22222222-2222-4222-8222-222222222222, dropping 99999999-9999-4999-8999-999999999999
    runs = cert_watch.watch(runner=f, openai_client=object())
    items = {i["sb_individualdevelopmentplanitemid"]: i for i in runs[0].idp["items"]}
    assert "99999999-9999-4999-8999-999999999999" in items and items["99999999-9999-4999-8999-999999999999"]["sb_name"] == "Kept?"
    assert "1 existing" in runs[0].errors["cert-watch-merge"]
    assert "RENEWAL_JSON" in f.inputs["learning-curator"]
    assert "GAPS_JSON" not in f.inputs["certification-guardian"]


def test_update_forces_contact_id_when_composer_drops_it():
    sofia = resolve_contact("sofia-novak")["contactid"]

    def runner(client, agent, text, tools):
        if agent == "pdp-composer":
            d = {"sb_individualdevelopmentplan": {"statuscode": 1}, "items": list(EXISTING["items"])}
            return AgentRun(agent, "```json\n" + json.dumps(d) + "\n```", d)
        return AgentRun(agent, "{}", {"items": []})

    run = cert_watch._update(sofia, EXISTING, [{"contact_id": sofia, "cert_id": "x", "name": "c",
                                                "status": "expired"}], runner, object())
    assert run.idp["sb_individualdevelopmentplan"]["sb_contactid"]["id"] == sofia
    assert not any("sb_contactid" in e for e in run.validation_errors)


def test_main_missing_project_string_exit_2(monkeypatch, capsys):
    monkeypatch.setattr(config, "settings", lambda: {"PROJECT_CONNECTION_STRING": None})
    monkeypatch.setattr(cert_watch, "_openai_client", lambda: pytest.fail("must not reach Azure"))
    assert cert_watch.main() == 2
    assert "PROJECT_CONNECTION_STRING" in capsys.readouterr().out


def test_watch_corrupt_pdp_warns_and_generates(out, monkeypatch, capsys):
    (out / "pdp").mkdir()
    (out / "pdp" / f"{SOFIA}.json").write_text("{oops", encoding="utf-8")
    monkeypatch.setattr(cert_watch, "generate_pdp",
                        lambda *a, **k: PdpRun(contact_id=SOFIA, target_job_profile_id=None, idp={"items": []}))
    runs = cert_watch.watch(runner=Fake(), openai_client=object())
    assert len(runs) == 1 and "unreadable" in capsys.readouterr().err
