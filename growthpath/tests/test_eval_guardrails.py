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


# ---- F2: error stages, budget check, remaining budget, guardian profile ----

from growthpath import budget  # noqa: E402
from growthpath.runtime import AgentRun  # noqa: E402

_PATHS = [("sb_learningpathtemplate", s) for s in
          ("data-engineering-path", "devops-reliability-path", "quality-engineering-path")]


def _over_draft():
    ids = [_cid(t, s) for t, s in _PATHS]
    assert budget.plan_hours(ids) > 52
    return {"sb_individualdevelopmentplan": {}, "citations": [], "total_hours": 1,
            "items": [{"sb_name": f"p{n}", "x_learningpathtemplateid": {"id": i}} for n, i in enumerate(ids)]}


def test_generate_error_key_is_stage_error():
    err = {"error": "Valid job profiles are: x"}

    def runner(client, agent, text, tools):
        if agent == "certification-guardian":
            return AgentRun(agent, json.dumps(err), err)
        return Fake()(client, agent, text, tools)

    run = orchestrator.generate_pdp("maya-chen", runner=runner, parallel=False, openai_client=object())
    assert "Valid job profiles" in run.errors["certification-guardian"]
    assert run.stages["certification-guardian"] is None


def test_error_key_with_contract_keys_is_not_error():
    from growthpath.runtime import stage_error
    assert stage_error("a", {"error": "x"}) is not None
    assert stage_error("a", {"error": "x", "items": []}) is None
    assert stage_error("a", {"items": []}) is None


def test_generate_budget_check_recorded():
    run = orchestrator.generate_pdp("maya-chen", runner=Fake(draft=_over_draft()), parallel=False,
                                    openai_client=object())
    msg = run.errors["budget-check"]
    assert "h planned, budget 52.0 h" in msg


def test_generate_budget_check_skipped_when_guard_flagged(monkeypatch):
    real = orchestrator.guard_learning

    def flagged(*a, **k):
        learning, report = real(*a, **k)
        return learning, {**report, "over_budget": True}

    monkeypatch.setattr(orchestrator, "guard_learning", flagged)
    run = orchestrator.generate_pdp("maya-chen", runner=Fake(draft=_over_draft()), parallel=False,
                                    openai_client=object())
    assert "budget-check" not in run.errors


def test_guard_base_hours_reduce_budget_and_renewals_always_kept():
    cid = resolve_contact("maya-chen")["contactid"]  # 52 h
    existing = [_cid("sb_learningpathtemplate", "data-engineering-path")]
    base_h = budget.plan_hours(existing)
    fit = _cid("sb_learningcoursetemplate", "code-review-practices")  # 6 h
    big = _cid("sb_learningpathtemplate", "devops-reliability-path")
    renew = _cid("sb_learningpathtemplate", "quality-engineering-path")
    gaps = [{"skill": "Cert A", "priority": "high"}]
    items = [_item("Cert A", renew), _item("other", big), _item("other2", fit)]
    learning, report = orchestrator.guard_learning(cid, {"items": items}, gaps, base_ids=existing)
    kept = [i["item_id"] for i in learning["items"]]
    assert renew in kept and big not in kept
    assert report["budget_hours"] == max(0.0, round(52 - base_h, 1))
    assert report["over_budget"] == (budget.plan_hours(existing + kept) > 52)


def test_guard_duplicate_item_id_is_not_dropped_when_kept():
    cid = resolve_contact("maya-chen")["contactid"]
    p = _cid("sb_learningpathtemplate", "data-engineering-path")
    q = _cid("sb_learningpathtemplate", "devops-reliability-path")
    gaps = [{"skill": "g1", "priority": "high"}, {"skill": "g2", "priority": "high"},
            {"skill": "g3", "priority": "medium"}]
    learning, report = orchestrator.guard_learning(
        cid, {"items": [_item("g1", p), _item("g2", q), _item("g3", p)]}, gaps)
    assert p not in report["dropped_over_budget"]
    assert [i["item_id"] for i in learning["items"]].count(p) == 1


def test_cert_watch_guardian_gets_profile_guid():
    sofia = resolve_contact("sofia-novak")
    f = Fake()
    existing = {"sb_individualdevelopmentplan": {"sb_individualdevelopmentplanid":
                "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"}, "items": []}
    cert_watch._update(sofia["contactid"], existing,
                       [{"contact_id": sofia["contactid"], "cert_id": "x", "name": "c", "status": "expired"}],
                       f, object())
    assert f"TARGET_JOB_PROFILE_ID: {sofia['sb_jobprofileid']['id']}" in f.inputs["certification-guardian"]


def test_cert_watch_error_stage_and_budget_check():
    sofia = resolve_contact("sofia-novak")["contactid"]
    err = {"error": "no profile"}

    def runner(client, agent, text, tools):
        if agent == "certification-guardian":
            return AgentRun(agent, "{}", err)
        if agent == "pdp-composer":
            d = _over_draft()
            return AgentRun(agent, "```json\n" + json.dumps(d) + "\n```", d)
        return Fake()(client, agent, text, tools)

    existing = {"sb_individualdevelopmentplan": {"sb_individualdevelopmentplanid":
                "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"}, "items": []}
    run = cert_watch._update(sofia, existing,
                             [{"contact_id": sofia, "cert_id": "x", "name": "c", "status": "expired"}],
                             runner, object())
    assert "no profile" in run.errors["certification-guardian"]
    assert "h planned, budget" in run.errors["budget-check"]


def test_guard_existing_idp_over_budget_clamps_remaining():
    cid = resolve_contact("maya-chen")["contactid"]  # 52 h
    existing = [_cid(t, s) for t, s in _PATHS]
    assert budget.plan_hours(existing) > 52
    renew = _cid("sb_learningcoursetemplate", "code-review-practices")
    other = _cid("sb_learningcoursetemplate", "mentoring-skills")
    learning, report = orchestrator.guard_learning(
        cid, {"items": [_item("Cert A", renew), _item("x", other)]},
        [{"skill": "Cert A", "priority": "high"}], base_ids=existing)
    assert [i["item_id"] for i in learning["items"]] == [renew]
    assert report["over_budget"] is True and report["budget_hours"] == 0.0


def test_guard_dedupes_shared_shortest_and_skips_unknown_ids():
    cid = resolve_contact("maya-chen")["contactid"]
    p = _cid("sb_learningpathtemplate", "data-engineering-path")
    ghost = "00000000-0000-4000-8000-0000000000aa"
    gaps = [{"skill": "g1", "priority": "high"}, {"skill": "g2", "priority": "high"}]
    learning, report = orchestrator.guard_learning(
        cid, {"items": [_item("g1", p), _item("g2", p), _item("g2", ghost)]}, gaps)
    assert [i["item_id"] for i in learning["items"]].count(p) == 1
    assert ghost not in [i["item_id"] for i in learning["items"]]
    assert report["dropped_unknown"] == [ghost]


def test_guard_drops_unknown_id_even_when_it_is_the_only_option():
    cid = resolve_contact("maya-chen")["contactid"]
    ghost = "00000000-0000-4000-8000-0000000000aa"
    learning, report = orchestrator.guard_learning(
        cid, {"items": [_item("g1", ghost)]}, [{"skill": "g1", "priority": "high"}])
    assert learning["items"] == []
    assert report["dropped_unknown"] == [ghost]


def test_guard_survives_odd_shapes():
    cid = resolve_contact("maya-chen")["contactid"]
    learning, report = orchestrator.guard_learning(cid, {"items": ["x", 3, None]}, ["not-a-dict"])
    assert learning["items"] == [] and report["dropped_unknown"] == []
    assert orchestrator.guard_learning(cid, "junk", [])[0]["items"] == []
