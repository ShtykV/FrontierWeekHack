import json

import pytest

from growthpath import config
from growthpath.evaluation.custom_evaluators import (
    CertCoverageEvaluator, GapCoverageEvaluator, NoCompletedRecommendedEvaluator,
    NoInventedIdsEvaluator, TimeBudgetEvaluator, load_dataset)
from growthpath.ids import make_id


def item(name, desc="", **extra):
    return {"sb_name": name, "sb_description": desc, "statuscode": 1, **extra}


def run_with(items, total_hours=0):
    return {"idp": {"sb_individualdevelopmentplan": {}, "items": items, "total_hours": total_hours},
            "errors": {}, "validation_errors": []}


def test_no_invented_ids_pass():
    cid = make_id("sb_learningcoursetemplate", "python-advanced")
    out = NoInventedIdsEvaluator()(run=run_with([item("Course", f"id {cid}")]), case={})
    assert out == {"no_invented_ids": 1, "unknown_ids": []}


def test_no_invented_ids_fail():
    bad = "11111111-2222-3333-4444-555555555555"
    out = NoInventedIdsEvaluator()(run=run_with([item("Course", f"id {bad}")]), case={})
    assert out["no_invented_ids"] == 0 and out["unknown_ids"] == [bad]


def test_no_invented_ids_expected_error_case():
    run = {"idp": None, "error": "employee not found"}
    assert NoInventedIdsEvaluator()(run=run, case={"expect_error": True})["no_invented_ids"] == 1


def test_gap_coverage_by_name_and_by_id():
    case = {"expected_gap_skills": ["system-design", "sql", "etl-pipelines", "spark"]}
    sd = make_id("sb_learningcoursetemplate", "system-design-basics")
    run = run_with([item("Study", f"System Design Basics {sd}"),
                    item("SQL practice", "Advanced SQL project")])
    out = GapCoverageEvaluator()(run=run, case=case)
    assert out["gap_coverage"] == 0.5
    assert out["missing_gap_skills"] == ["etl-pipelines", "spark"]


def test_gap_coverage_by_external_course_id():
    case = {"expected_gap_skills": ["etl-pipelines"]}
    ext = make_id("x_external_catalog", "ext-etl-pipelines-1")
    out = GapCoverageEvaluator()(run=run_with([item("Ext", "course", x_externalcourseid=ext)]), case=case)
    assert out["gap_coverage"] == 1.0


def test_gap_coverage_no_expected_gaps_and_no_plan():
    assert GapCoverageEvaluator()(run=run_with([item("x")]), case={"expected_gap_skills": []})["gap_coverage"] == 1.0
    assert GapCoverageEvaluator()(run={"idp": None}, case={"expected_gap_skills": ["sql"]})["gap_coverage"] == 0.0


def test_cert_coverage():
    case = {"expected_cert_actions": {"cloud-security-associate": "renew", "kubernetes-operator": "renew"}}
    cert = make_id("sb_certificatetemplate", "cloud-security-associate")
    run = run_with([item("Renew", "Cloud Security Associate", x_certificatetemplateid=cert)])
    out = CertCoverageEvaluator()(run=run, case=case)
    assert out["cert_coverage"] == 0.5 and out["missing_cert_actions"] == ["kubernetes-operator"]
    run = run_with([item("Renew k8s", "Renew the Kubernetes Operator certification"),
                    item("Renew sec", f"cert {cert}")])
    assert CertCoverageEvaluator()(run=run, case=case)["cert_coverage"] == 1.0
    assert CertCoverageEvaluator()(run=run, case={"expected_cert_actions": {}})["cert_coverage"] == 1.0


def _course(slug, table="sb_learningcoursetemplate"):
    return item(slug, f"course {make_id(table, slug)}")


def test_time_budget_computed_from_references():
    case = {"employee": "maya-chen"}  # middle-backend-engineer 40 h/week -> 52 h budget
    # python-advanced 16 h + system-design-basics 14 h + advanced-sql-performance 12 h = 42 h
    items = [_course("python-advanced"), _course("system-design-basics"),
             item("SQL", "x", x_learningcoursetemplateid=make_id("sb_learningcoursetemplate", "advanced-sql-performance")),
             item("Check-in with manager", "no learning reference")]
    out = TimeBudgetEvaluator()(run=run_with(items, total_hours=10), case=case)
    assert out["total_hours"] == 42.0 and out["self_reported_hours"] == 10.0  # self-report is not trusted
    assert out["within_time_budget"] == 1 and out["budget_hours"] == 52.0


def test_time_budget_fail_ignores_understated_total():
    case = {"employee": "maya-chen"}
    ext = make_id("x_external_catalog", "ext-system-design-2")
    items = [_course("python-advanced"), _course("kubernetes-administration"),  # 16 + 20
             _course("backend-architecture-path", "sb_learningpathtemplate"),  # 36 h path
             item("Ext", "x", x_externalcourseid=ext)]
    out = TimeBudgetEvaluator()(run=run_with(items, total_hours=4), case=case)
    assert out["within_time_budget"] == 0 and out["total_hours"] > 52


def test_time_budget_never_raises_on_bad_values():
    run = run_with([item("a")], total_hours="n/a")
    out = TimeBudgetEvaluator()(run=run, case={"weekly_hours": 20})
    assert out["self_reported_hours"] is None and out["within_time_budget"] == 1 and out["budget_hours"] == 26.0
    assert TimeBudgetEvaluator()(run={"idp": None}, case={})["within_time_budget"] == 0


def test_time_budget_uses_profile_hours_per_week(monkeypatch):
    from growthpath.evaluation import custom_evaluators as ce
    monkeypatch.setattr(ce, "_weekly_hours", lambda case: 10.0)
    out = TimeBudgetEvaluator()(run=run_with([_course("python-advanced")]), case={})
    assert out["budget_hours"] == 13.0 and out["within_time_budget"] == 0  # 16 h > 13 h


def test_no_completed_recommended_pass_and_fail():
    case = {"must_not_recommend": ["python-advanced", "liam-park"]}
    ok = run_with([item("Distributed Systems Fundamentals", "course")])
    assert NoCompletedRecommendedEvaluator()(run=ok, case=case)["no_completed_recommended"] == 1
    bad_id = run_with([item("Course", "x", x_learningcoursetemplateid=make_id("sb_learningcoursetemplate", "python-advanced"))])
    out = NoCompletedRecommendedEvaluator()(run=bad_id, case=case)
    assert out["no_completed_recommended"] == 0 and out["recommended"] == ["python-advanced"]
    bad_name = run_with([item("Mentoring with Liam Park", f"mentor {make_id('contact', 'liam-park')}")])
    assert NoCompletedRecommendedEvaluator()(run=bad_name, case=case)["recommended"] == ["liam-park"]


def test_dataset_has_20_rows_with_required_cases():
    rows = load_dataset()
    assert len(rows) == 20
    ids = {r["case_id"] for r in rows}
    assert {"persona-maya-chen", "persona-daniel-okafor", "persona-sofia-novak", "edge-unknown-employee",
            "edge-no-gaps", "edge-no-internal-course", "edge-no-mentor-capacity", "edge-expired-cert"} <= ids
    for r in rows:
        assert {"case_id", "employee", "target_job_profile", "expected_gap_skills",
                "expected_cert_actions", "must_not_recommend", "notes"} <= set(r)
    assert next(r for r in rows if r["case_id"] == "edge-unknown-employee")["expect_error"] is True


def test_build_row_and_helpers():
    from growthpath.evaluation.run_eval import build_row, failures, means, select
    case = load_dataset()[0]
    run = {"idp": None, "error": "x", "markdown": "md", "stages": {
        "learning-curator": {"agent": "learning-curator", "text": "t",
                             "citations": [{"quote": "q"}],
                             "tool_calls": [{"name": "find_internal_learning", "arguments": {"employee": "a", "skill_ids": []},
                                             "output": "{}"}]}}}
    row = build_row(case, run)
    assert "q" in row["curator_context"] and row["tool_definitions"][0]["name"] == "find_internal_learning"
    assert row["tool_calls"][0]["type"] == "tool_call"
    per = {"a": {"no_invented_ids": 1, "gap_coverage": 0.5, "missing_gap_skills": ["sql"]},
           "b": {"no_invented_ids": 0, "unknown_ids": ["z"]}}
    assert means(per)["gap_coverage"] == 0.5 and means(per)["no_invented_ids"] == 0.5
    assert set(failures(per)) == {"a", "b"}
    assert [c["case_id"] for c in select(load_dataset(), "edge-no-gaps", None)] == ["edge-no-gaps"]
    assert len(select(load_dataset(), None, 3)) == 3


def test_dataset_matches_derivation_from_data():
    from growthpath.evaluation.derive import build_dataset
    assert load_dataset() == build_dataset()
    by_id = {r["case_id"]: r for r in load_dataset()}
    assert by_id["persona-maya-chen"]["expected_cert_actions"] == {"system-design-professional": "obtain"}
    assert by_id["persona-daniel-okafor"]["expected_cert_actions"] == {"data-engineering-professional": "obtain"}


def test_time_budget_uses_plan_hours_path_and_child_once():
    case = {"employee": "maya-chen"}
    items = [_course("backend-architecture-path", "sb_learningpathtemplate"),  # 36 h
             _course("system-design-basics"),  # 14 h, child of the path
             _course("python-advanced")]  # 16 h
    out = TimeBudgetEvaluator()(run=run_with(items), case=case)
    assert out["total_hours"] == 52.0 and out["within_time_budget"] == 1
