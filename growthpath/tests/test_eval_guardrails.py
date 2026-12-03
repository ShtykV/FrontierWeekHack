import json

from growthpath import orchestrator, cert_watch
from growthpath.evaluation.custom_evaluators import (
    GapCoverageEvaluator, NoCompletedRecommendedEvaluator, load_dataset)
from growthpath.ids import make_id
from growthpath.tests.test_orchestrator import Fake, _item, _local_tracer
from growthpath.tools import resolve_contact


def _cid(table, slug):
    return make_id(table, slug)


def _run(items):
    return {"idp": {"items": items}}


def test_guard_attrs_on_compose_span_generate(monkeypatch):
    exporter = _local_tracer(monkeypatch)
    orchestrator.generate_pdp("maya-chen", runner=Fake(), openai_client=object())
    span = next(s for s in exporter.get_finished_spans() if s.name == "pdp.compose")
    for key in ("dropped_completed", "dropped_over_budget", "kept_hours", "budget_hours", "over_budget"):
        assert f"growthpath.{key}" in span.attributes, key


def test_guard_attrs_on_compose_span_cert_watch(monkeypatch):
    exporter = _local_tracer(monkeypatch)
    sofia = resolve_contact("sofia-novak")["contactid"]
    existing = {"sb_individualdevelopmentplan": {"sb_individualdevelopmentplanid":
                "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"}, "items": []}
    row = [{"contact_id": sofia, "cert_id": "x", "name": "c", "status": "expired"}]
    cert_watch._update(sofia, existing, row, Fake(), object())
    span = next(s for s in exporter.get_finished_spans() if s.name == "pdp.compose")
    assert "growthpath.budget_hours" in span.attributes and "growthpath.over_budget" in span.attributes


def test_guard_keeps_shortest_item_for_high_gap_even_over_budget():
    cid = resolve_contact("maya-chen")["contactid"]  # budget 52 h
    a = _cid("sb_learningpathtemplate", "data-engineering-path")  # 40 h?
    b = _cid("sb_learningpathtemplate", "devops-reliability-path")
    c = _cid("sb_learningpathtemplate", "quality-engineering-path")
    gaps = [{"skill": "g1", "priority": "high"}, {"skill": "g2", "priority": "high"},
            {"skill": "g3", "priority": "high"}]
    learning, report = orchestrator.guard_learning(
        cid, {"items": [_item("g1", a), _item("g2", b), _item("g3", c)]}, gaps)
    from growthpath import budget
    total = budget.plan_hours([a, b, c])
    assert total > 52  # the fixture really exceeds the budget
    assert len(learning["items"]) == 3  # every high gap keeps its item
    assert report["over_budget"] is True and report["kept_hours"] == total


def test_guard_high_gap_keeps_shortest_option():
    cid = resolve_contact("maya-chen")["contactid"]
    long_ = _cid("sb_learningpathtemplate", "backend-architecture-path")  # 36 h
    short = _cid("sb_learningcoursetemplate", "code-review-practices")  # 6 h
    learning, report = orchestrator.guard_learning(
        cid, {"items": [_item("g", long_), _item("g", short)]}, [{"skill": "g", "priority": "high"}])
    assert short in [i["item_id"] for i in learning["items"]]
    assert report["over_budget"] is False


def test_no_completed_ignores_cited_library_file_names():
    case = {"must_not_recommend": ["cloud-security-basics"]}
    lib = _cid("sb_learningcoursetemplate", "cloud-security-basics")
    path = _cid("sb_learningpathtemplate", "cloud-security-path")
    item = {"sb_name": "Cloud Security Path", "x_learningcoursetemplateid": path,
            "sb_description": f"Cloud Security Basics is cited. Source file {lib}.md."}
    assert NoCompletedRecommendedEvaluator()(run=_run([item]), case=case)["no_completed_recommended"] == 1
    real = {"sb_name": "Cloud Security Basics", "x_learningcoursetemplateid": lib, "sb_description": ""}
    assert NoCompletedRecommendedEvaluator()(run=_run([real]), case=case)["no_completed_recommended"] == 0
    by_ref = {"sb_name": "Course", "sb_description": f"course id {lib}"}
    assert NoCompletedRecommendedEvaluator()(run=_run([by_ref]), case=case)["no_completed_recommended"] == 0


def test_no_completed_mentor_name_still_caught():
    case = {"must_not_recommend": ["liam-park"]}
    item = {"sb_name": "Mentoring with Liam Park", "sb_description": "mentor"}
    assert NoCompletedRecommendedEvaluator()(run=_run([item]), case=case)["no_completed_recommended"] == 0


def test_gap_coverage_is_high_priority_only_and_all_is_informational():
    case = {"expected_gap_skills": ["sql", "communication"], "expected_high_gap_skills": ["sql"]}
    item = {"sb_name": "SQL course", "sb_description": "teaches sql"}
    out = GapCoverageEvaluator()(run=_run([item]), case=case)
    assert out["gap_coverage"] == 1.0 and out["gap_coverage_all"] == 0.5
    assert out["missing_gap_skills"] == []
    out = GapCoverageEvaluator()(run=_run([]), case=case)
    assert out["gap_coverage"] == 0.0 and out["gap_coverage_all"] == 0.0


def test_dataset_has_high_gap_skills_subset():
    from growthpath import tools
    for row in load_dataset():
        assert "expected_high_gap_skills" in row
        assert set(row["expected_high_gap_skills"]) <= set(row["expected_gap_skills"])
    maya = next(r for r in load_dataset() if r["case_id"] == "persona-maya-chen")
    assert "system-design" in maya["expected_high_gap_skills"]
