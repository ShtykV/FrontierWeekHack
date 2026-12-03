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
