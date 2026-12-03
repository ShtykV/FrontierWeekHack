from pathlib import Path

import pytest

from growthpath import config

CID = "1c8edd8a-fca3-56fe-baa4-8c25164d19d8"  # maya-chen
APP = str(Path(__file__).resolve().parent.parent / "app.py")


def test_app_renders_replay_for_maya():
    if not (Path(config.OUTPUT_DIR) / "runs" / f"{CID}.json").exists():
        pytest.skip("saved run for maya-chen is missing")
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

