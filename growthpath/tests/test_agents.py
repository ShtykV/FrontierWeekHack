import re
from pathlib import Path

from growthpath import agents, config
from growthpath.tools import TOOL_SCHEMAS

NAMES = {"skills-gap-analyst", "learning-curator", "mentor-matcher",
         "certification-guardian", "pdp-composer"}


def test_five_specs_with_expected_names():
    assert set(agents.AGENT_SPECS) == NAMES
    for name, spec in agents.AGENT_SPECS.items():
        assert spec.name == name


def test_specs_reference_known_tools():
    for spec in agents.AGENT_SPECS.values():
        for tool in spec.tools:
            assert tool in TOOL_SCHEMAS


def test_tool_assignment():
    s = agents.AGENT_SPECS
    assert s["skills-gap-analyst"].tools == ["get_employee_profile", "get_skill_gaps"]
    assert s["learning-curator"].tools == ["find_internal_learning", "search_external_catalog"]
    assert s["learning-curator"].file_search is True
    assert s["mentor-matcher"].tools == ["find_mentors"]
    assert s["certification-guardian"].tools == ["get_employee_certificates", "get_certification_requirements"]
    assert s["pdp-composer"].tools == []
    assert sum(sp.file_search for sp in s.values()) == 1


def test_composer_uses_composer_model():
    for name, spec in agents.AGENT_SPECS.items():
        expected = "COMPOSER_MODEL_DEPLOYMENT_NAME" if name == "pdp-composer" else "MODEL_DEPLOYMENT_NAME"
        assert spec.model_env == expected
    assert "COMPOSER_MODEL_DEPLOYMENT_NAME" in config.settings()


def test_resolve_model_falls_back(monkeypatch):
    monkeypatch.setattr(agents, "settings", lambda: {"MODEL_DEPLOYMENT_NAME": "m1",
                                                      "COMPOSER_MODEL_DEPLOYMENT_NAME": None})
    assert agents.resolve_model(agents.AGENT_SPECS["pdp-composer"]) == "m1"
    monkeypatch.setattr(agents, "settings", lambda: {"MODEL_DEPLOYMENT_NAME": "m1",
                                                      "COMPOSER_MODEL_DEPLOYMENT_NAME": "o4"})
    assert agents.resolve_model(agents.AGENT_SPECS["pdp-composer"]) == "o4"
    assert agents.resolve_model(agents.AGENT_SPECS["learning-curator"]) == "m1"


def test_prompts_exist_and_contain_contract():
    for spec in agents.AGENT_SPECS.values():
        text = (agents.PROMPTS_DIR / spec.prompt_file).read_text(encoding="utf-8")
        assert "Never invent IDs" in text
        assert re.search(r"```json", text)


def test_composer_prompt_rules():
    text = (agents.PROMPTS_DIR / agents.AGENT_SPECS["pdp-composer"].prompt_file).read_text(encoding="utf-8")
    for needle in ("x_itemtemplateid", "MODE: UPDATE", "EXISTING_IDP", "AS_OF_DATE + 90 days",
                   "10%", "sb_developmentmethodid", "statuscode", "sb_individualdevelopmentplanitemid"):
        assert needle in text
    assert "sb_individualdevelopmentplanid" in text and "do not" in text.lower()


def test_curator_prompt_rules():
    text = (agents.PROMPTS_DIR / agents.AGENT_SPECS["learning-curator"].prompt_file).read_text(encoding="utf-8")
    for needle in ("path", "module", "completed", "progress", "citation"):
        assert needle in text.lower()


def test_prompts_name_every_orchestrator_label():
    from growthpath import orchestrator
    src = Path(orchestrator.__file__).read_text(encoding="utf-8")
    assert set(agents.INPUT_LABELS) == set(agents.AGENT_SPECS)
    for name, labels in agents.INPUT_LABELS.items():
        text = (agents.PROMPTS_DIR / agents.AGENT_SPECS[name].prompt_file).read_text(encoding="utf-8")
        for label in labels:
            assert label in text, (name, label)
            assert label in src, label  # orchestrator really sends it


def test_gap_prompt_carries_current_profile():
    text = (agents.PROMPTS_DIR / "skills_gap_analyst.md").read_text(encoding="utf-8")
    assert "current_job_profile_id" in text and '"none"' in text


def test_composer_prompt_pacing_and_readable_markdown():
    text = (agents.PROMPTS_DIR / "pdp_composer.md").read_text(encoding="utf-8")
    for needle in ("Pacing", "weeks 4, 8 and 12", "Never show a raw GUID", "Sources", "full name"):
        assert needle in text


def test_name_source_and_budget_fields():
    gap = (agents.PROMPTS_DIR / "skills_gap_analyst.md").read_text(encoding="utf-8")
    assert "employee_name" in gap and "current_role" in gap
    cur = (agents.PROMPTS_DIR / "learning_curator.md").read_text(encoding="utf-8")
    assert "source_file" in cur
    comp = (agents.PROMPTS_DIR / "pdp_composer.md").read_text(encoding="utf-8")
    assert "GAPS_JSON.employee_name" in comp and "source_file" in comp and "x 13 weeks" in comp
    assert "2027-03-03" not in comp and "2026-12-03" not in comp


def test_gap_prompt_does_not_call_idp_template():
    gap = (agents.PROMPTS_DIR / "skills_gap_analyst.md").read_text(encoding="utf-8")
    assert "get_idp_template" not in gap
    assert "current_job_profile_id" in gap and "target_job_profile_id" in gap


def test_composer_prompt_names_guardrail():
    text = (agents.PROMPTS_DIR / "pdp_composer.md").read_text(encoding="utf-8")
    assert "GUARDRAIL_JSON" in text and "GUARDRAIL_JSON" in agents.INPUT_LABELS["pdp-composer"]
