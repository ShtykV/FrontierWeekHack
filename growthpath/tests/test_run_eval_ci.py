import json
from pathlib import Path

import pytest

from growthpath import config
from growthpath.evaluation import run_eval

FIXTURES = Path(run_eval.__file__).parent / "fixtures" / "runs"
CASES = "persona-maya-chen,persona-daniel-okafor,persona-sofia-novak"


def _argv(*extra):
    return ["--replay", "--custom-only", "--runs-dir", str(FIXTURES), "--cases", CASES, "--no-foundry", *extra]


@pytest.fixture(autouse=True)
def tmp_output(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)


def test_custom_only_replay_from_fixtures_passes_gate(tmp_path):
    code = run_eval.main(_argv("--fail-below", "no_invented_ids=1.0", "--fail-below", "gap_coverage=0.8"))
    assert code == 0
    means = json.loads((tmp_path / "eval" / "results.json").read_text(encoding="utf-8"))["means"]
    assert means["no_invented_ids"] == 1.0 and means["groundedness"] is None


def test_gate_fails_below_minimum(capsys):
    assert run_eval.main(_argv("--fail-below", "gap_coverage=0.99")) == 1
    assert "GATE FAILED: gap_coverage" in capsys.readouterr().err


def test_runs_dir_needs_replay():
    with pytest.raises(SystemExit):
        run_eval.main(["--runs-dir", str(FIXTURES), "--custom-only"])


def test_bad_gate_metric():
    with pytest.raises(SystemExit):
        run_eval.main(_argv("--fail-below", "nope=1"))


def test_missing_run_in_runs_dir_is_an_error_row(tmp_path):
    case = {"case_id": "c", "employee": "maya-chen"}
    out = run_eval.run_case(case, replay=True, runs_dir=tmp_path)
    assert out["idp"] is None and "No saved run" in out["error"]


def test_ci_fixtures_are_named_by_case_id():
    assert {p.stem for p in FIXTURES.glob("*.json")} == set(CASES.split(","))


def test_stale_run_is_reported_not_scored_as_pass(tmp_path):
    case = {"case_id": "c", "employee": "maya-chen", "target_job_profile": "senior-backend-engineer"}
    (tmp_path / "c.json").write_text(json.dumps({"contact_id": "x", "target_job_profile_id": None,
                                                  "idp": {"items": []}}), encoding="utf-8")
    out = run_eval.run_case(case, replay=True, runs_dir=tmp_path)
    assert out["idp"] is None and out["stale"] is True and "stale run" in out["error"]
    ok = {**case, "target_job_profile": None}
    assert run_eval.run_case(ok, replay=True, runs_dir=tmp_path)["error"] is None


def test_live_saves_under_eval_runs_not_demo_runs(tmp_path, monkeypatch):
    from growthpath import orchestrator, store
    monkeypatch.setattr(orchestrator, "generate_pdp", lambda emp, target=None, **k: orchestrator.PdpRun(
        contact_id="cid", target_job_profile_id=target, idp={"items": []}))
    case = {"case_id": "persona-x", "employee": "maya-chen", "target_job_profile": "senior-backend-engineer"}
    out = run_eval.run_case(case, replay=False)
    assert out["idp"] == {"items": []}
    assert (tmp_path / "eval" / "runs" / "persona-x.json").exists()
    assert not (tmp_path / "runs").exists()
    assert run_eval.run_case(case, replay=True)["error"] is None  # default replay dir is the same


def test_live_main_sets_up_tracing(monkeypatch):
    from growthpath import tracing
    calls = []
    monkeypatch.setattr(tracing, "setup_tracing", lambda *a, **k: calls.append(1))
    monkeypatch.setattr(run_eval, "run_case", lambda case, **k: {"idp": None, "error": "x"})
    run_eval.main(["--cases", "persona-maya-chen", "--custom-only"])
    assert calls == []  # custom-only: no Azure
    monkeypatch.setattr(run_eval, "_evaluate_all", lambda *a, **k: {"rows": []})
    run_eval.main(["--cases", "persona-maya-chen", "--no-foundry"])
    assert calls == [1]
