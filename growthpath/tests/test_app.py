import shutil
from pathlib import Path

from growthpath import config

CID = "1c8edd8a-fca3-56fe-baa4-8c25164d19d8"  # maya-chen
APP = str(Path(__file__).resolve().parent.parent / "app.py")


FIXTURE = Path(__file__).resolve().parent.parent / "evaluation" / "fixtures" / "runs" / "persona-maya-chen.json"


def test_app_renders_replay_for_maya(tmp_path, monkeypatch):
    (tmp_path / "runs").mkdir()
    shutil.copy(FIXTURE, tmp_path / "runs" / f"{CID}.json")
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    at.selectbox[0].select("Maya Chen")
    at.button(key="generate").click().run()
    assert not at.exception
    assert at.tabs
    from growthpath.store import load_run
    plan = load_run(CID).markdown
    assert plan and any(plan[:40] in m.value for m in at.markdown), "Plan markdown should render"
    assert at.button(key="run_watch").disabled



def test_app_live_without_project_string_shows_error(monkeypatch):
    monkeypatch.setattr(config, "settings", lambda: {"PROJECT_CONNECTION_STRING": None})
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.radio[0].set_value("Live")
    at.button(key="generate").click().run()
    assert not at.exception
    assert any("PROJECT_CONNECTION_STRING" in e.value for e in at.error)
