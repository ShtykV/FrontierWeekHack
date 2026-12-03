import json
import threading

import pytest

from growthpath import orchestrator
from growthpath.orchestrator import generate_pdp
from growthpath.runtime import AgentRun, StageError
from growthpath.tools import resolve_contact

GAP = {"employee_id": "x", "target_role": "Senior", "gaps": [{"skill": "System design"}]}
NO_GAP = {"employee_id": "x", "target_role": "Senior", "gaps": []}
BAD_DRAFT = {"sb_individualdevelopmentplan": {"statuscode": 1,
             "sb_contactid": {"id": "00000000-0000-0000-0000-00000000dead"}},
             "items": [{"statuscode": 1, "x_itemtemplateid": "nope"}], "citations": [], "total_hours": 1}


class Fake:
    def __init__(self, gap=GAP, fail=(), draft=BAD_DRAFT):
        self.calls, self.inputs, self.fail, self.gap, self.draft = [], {}, set(fail), gap, draft
        self.threads = {}
        self.lock = threading.Lock()

    def __call__(self, client, agent, text, tools):
        with self.lock:
            self.calls.append(agent)
            self.inputs[agent] = text
        if agent in self.fail:
            raise StageError(agent, "boom")
        if agent == "skills-gap-analyst":
            data = self.gap
        elif agent == "pdp-composer":
            data = self.draft
            return AgentRun(agent, "```json\n" + json.dumps(data) + "\n```\n# Plan\nHello", data)
        else:
            data = {"items": []}
        return AgentRun(agent, json.dumps(data), data)


def test_generate_calls_stages_in_order_sequential():
    f = Fake()
    generate_pdp("maya-chen", runner=f, parallel=False, openai_client=object())
    assert f.calls == ["skills-gap-analyst", "learning-curator", "mentor-matcher",
                       "certification-guardian", "pdp-composer"]


def test_generate_parallel_runs_all_and_composer_last():
    f = Fake()
    run = generate_pdp("maya-chen", runner=f, openai_client=object())
    assert f.calls[0] == "skills-gap-analyst" and f.calls[-1] == "pdp-composer"
    assert len(f.calls) == 5
    assert run.markdown.startswith("# Plan")
    assert run.trace_id is None or len(run.trace_id) == 32


def test_generate_skips_specialists_when_no_gaps():
    f = Fake(gap=NO_GAP)
    generate_pdp("maya-chen", runner=f, parallel=False, openai_client=object())
    assert f.calls == ["skills-gap-analyst", "certification-guardian", "pdp-composer"]


def test_specialist_failure_is_recorded_and_composer_runs():
    f = Fake(fail={"mentor-matcher"})
    run = generate_pdp("maya-chen", runner=f, parallel=False, openai_client=object())
    assert "mentor-matcher" in run.errors
    assert run.stages["mentor-matcher"] is None
    assert "pdp-composer" in f.calls
    assert "STAGE_ERRORS" in f.inputs["pdp-composer"]


def test_gap_failure_means_no_idp():
    f = Fake(fail={"skills-gap-analyst"})
    run = generate_pdp("maya-chen", runner=f, openai_client=object())
    assert run.idp is None and "skills-gap-analyst" in run.errors
    assert f.calls == ["skills-gap-analyst"]


def test_composer_failure_means_no_idp():
    f = Fake(fail={"pdp-composer"})
    run = generate_pdp("maya-chen", runner=f, parallel=False, openai_client=object())
    assert run.idp is None and "pdp-composer" in run.errors


def test_validation_errors_attached():
    run = generate_pdp("maya-chen", runner=Fake(), parallel=False, openai_client=object())
    assert run.validation_errors
    assert run.idp is not None


def test_unknown_employee_raises_before_any_agent():
    f = Fake()
    with pytest.raises(LookupError):
        generate_pdp("nobody", runner=f, openai_client=object())
    assert f.calls == []


def test_cli_unknown_employee_exit_2(capsys):
    assert orchestrator.main(["--employee", "nobody"]) == 2
    assert "employee not found" in capsys.readouterr().out


def _local_tracer(monkeypatch):
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(trace, "get_tracer", lambda *a, **k: provider.get_tracer("test"))
    return exporter


def test_parallel_stages_share_trace(monkeypatch):
    from opentelemetry import trace
    exporter = _local_tracer(monkeypatch)
    seen = {}

    def runner(client, agent, text, tools):
        seen[agent] = trace.get_current_span().get_span_context().trace_id
        return Fake()(client, agent, text, tools)

    generate_pdp("maya-chen", runner=runner, openai_client=object())
    assert len({seen[a] for a in ("learning-curator", "mentor-matcher", "certification-guardian")}) == 1
    assert seen["learning-curator"] == seen["skills-gap-analyst"] != 0
    assert {s.context.trace_id for s in exporter.get_finished_spans()} == {seen["learning-curator"]}


def test_stage_span_names(monkeypatch):
    exporter = _local_tracer(monkeypatch)
    generate_pdp("maya-chen", runner=Fake(), openai_client=object())
    names = {s.name for s in exporter.get_finished_spans()}
    assert names == {"pdp.generate", "pdp.gap_analysis", "pdp.curation", "pdp.mentor_match",
                     "pdp.cert_check", "pdp.compose"}


def test_cli_replay_no_azure_and_sources(monkeypatch, tmp_path, capsys):
    from growthpath import config, store
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    cid = resolve_contact("maya-chen")["contactid"]
    cur = AgentRun("learning-curator", "t", {}, citations=[
        {"file_id": "f", "filename": "abc-123.md", "quote": "q"},
        {"file_id": "f", "filename": "abc-123.md", "quote": "q2"}])
    store.save_run(orchestrator.PdpRun(cid, None, stages={"learning-curator": cur},
                                       idp={"items": []}, markdown="# Plan\u202fok", trace_id="t1"))
    monkeypatch.setattr(orchestrator, "generate_pdp",
                        lambda *a, **k: pytest.fail("live call in replay"))
    monkeypatch.setattr(orchestrator, "_openai_client",
                        lambda: pytest.fail("client created in replay"))
    assert orchestrator.main(["--employee", "maya-chen", "--replay"]) == 0
    out = capsys.readouterr().out
    assert "Sources:" in out and out.count("abc-123.md (template abc-123)") == 1
    assert "Validation: OK" in out and "Trace ID: t1" in out


def test_cli_replay_missing_run(monkeypatch, tmp_path, capsys):
    from growthpath import config
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    assert orchestrator.main(["--employee", "maya-chen", "--replay"]) == 2
    assert "run live first" in capsys.readouterr().out


def test_cli_stdout_reconfigured_utf8(monkeypatch, tmp_path):
    import io
    from growthpath import config, store
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    cid = resolve_contact("maya-chen")["contactid"]
    store.save_run(orchestrator.PdpRun(cid, None, idp={}, markdown="a\u202fb"))
    raw = io.BytesIO()
    monkeypatch.setattr("sys.stdout", io.TextIOWrapper(raw, encoding="cp1251"))
    assert orchestrator.main(["--employee", "maya-chen", "--replay"]) == 0
    import sys
    sys.stdout.flush()
    assert "a\u202fb".encode("utf-8") in raw.getvalue()


def test_cli_replay_corrupt_run_exit_2(monkeypatch, tmp_path, capsys):
    from growthpath import config
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    cid = resolve_contact("maya-chen")["contactid"]
    (tmp_path / "runs").mkdir()
    (tmp_path / "runs" / f"{cid}.json").write_text("{bad", encoding="utf-8")
    assert orchestrator.main(["--employee", "maya-chen", "--replay"]) == 2
    assert "run live again" in capsys.readouterr().out


# ---- normalize_idp

def _draft(cid, items=None, end="2027-03-01"):
    return {"sb_individualdevelopmentplan": {
        "statuscode": 2, "sb_startdate": "2026-12-03", "sb_enddate": end,
        "sb_contactid": {"id": cid, "logicalname": "contact", "name": "X"}},
        "items": items if items is not None else [], "citations": [], "total_hours": 1}


def test_normalize_fixes_89_day_draft_and_validates():
    from growthpath.validation import validate_idp_draft
    cid = resolve_contact("maya-chen")["contactid"]
    d = _draft(cid, end="2027-03-01")
    d["items"] = [{"statuscode": 3}]
    assert any("days" in e for e in validate_idp_draft(d, cid))
    n = orchestrator.normalize_idp(d)
    plan = n["sb_individualdevelopmentplan"]
    assert plan["sb_startdate"] == "2026-12-03" and plan["sb_enddate"] == "2027-03-03"
    assert plan["statuscode"] == 1 and n["items"][0]["statuscode"] == 1
    assert not [e for e in validate_idp_draft(n, cid) if "days" in e or "statuscode" in e]
    assert d["sb_individualdevelopmentplan"]["statuscode"] == 2  # input untouched


def test_normalize_replaces_malformed_and_duplicate_item_ids():
    import uuid
    good = str(uuid.uuid4())
    items = [{"sb_individualdevelopmentplanitemid": good}, {"sb_individualdevelopmentplanitemid": good},
             {"sb_individualdevelopmentplanitemid": "abc"}, {}]
    n = orchestrator.normalize_idp(_draft("c", items))
    ids = [i["sb_individualdevelopmentplanitemid"] for i in n["items"]]
    assert ids[0] == good and len(set(ids)) == 4
    assert all(uuid.UUID(i) for i in ids)


def test_normalize_keeps_existing_ids_and_status():
    existing = {"sb_individualdevelopmentplan": {"sb_individualdevelopmentplanid": "11111111-1111-4111-8111-111111111111"},
                "items": [{"sb_individualdevelopmentplanitemid": "22222222-2222-4222-8222-222222222222", "statuscode": 2}]}
    items = [{"sb_individualdevelopmentplanitemid": "22222222-2222-4222-8222-222222222222", "statuscode": 1},
             {"sb_individualdevelopmentplanitemid": "33333333-3333-4333-8333-333333333333", "statuscode": 5}]
    n = orchestrator.normalize_idp(_draft("c", items), existing=existing)
    assert n["sb_individualdevelopmentplan"]["sb_individualdevelopmentplanid"] == "11111111-1111-4111-8111-111111111111"
    assert n["items"][0]["statuscode"] == 2 and n["items"][1]["statuscode"] == 1


def test_normalize_removes_parent_lookup_and_clamps_dates():
    items = [{"sb_individualdevelopmentplanid": {"id": "x"}, "sb_startdate": "2026-01-01",
              "sb_enddate": "2030-01-01"}]
    n = orchestrator.normalize_idp(_draft("c", items))
    assert "sb_individualdevelopmentplanid" not in n["items"][0]
    assert n["items"][0]["sb_startdate"] == "2026-12-03" and n["items"][0]["sb_enddate"] == "2027-03-03"


def test_generate_corrects_contact_id_and_dates():
    cid = resolve_contact("maya-chen")["contactid"]
    d = _draft("00000000-0000-0000-0000-00000000dead", [{"statuscode": 1}], end="2027-03-01")
    run = generate_pdp("maya-chen", runner=Fake(draft=d), parallel=False, openai_client=object())
    plan = run.idp["sb_individualdevelopmentplan"]
    assert plan["sb_contactid"]["id"] == cid and plan["sb_contactid"]["name"] == "X"
    assert plan["sb_enddate"] == "2027-03-03"


def _item(gap, iid):
    return {"gap_skill": gap, "source": "internal", "item_id": iid, "title": gap, "provider": "x",
            "duration_hours": 0, "source_file": None, "citation": None}


def _cid(table, slug):
    from growthpath.ids import make_id
    return make_id(table, slug)


def test_guard_drops_completed_items():
    cid = resolve_contact("maya-chen")["contactid"]
    done = _cid("sb_learningcoursetemplate", "python-advanced")  # completed by maya
    ok = _cid("sb_learningcoursetemplate", "api-design-rest")
    learning, report = orchestrator.guard_learning(
        cid, {"items": [_item("python", done), _item("api-design", ok)]},
        [{"skill": "python", "priority": "low"}, {"skill": "api-design", "priority": "low"}])
    assert [i["item_id"] for i in learning["items"]] == [ok]
    assert report["dropped_completed"] == [done] and report["dropped_over_budget"] == []


def test_guard_caps_budget_in_priority_order():
    cid = resolve_contact("maya-chen")["contactid"]  # budget 52 h
    low = _cid("sb_learningcoursetemplate", "mentoring-skills")  # 8 h
    high_a = _cid("sb_learningpathtemplate", "backend-architecture-path")  # 36 h
    high_b = _cid("sb_learningcoursetemplate", "code-review-practices")  # 6 h
    med = _cid("sb_learningcoursetemplate", "distributed-systems-fundamentals")  # 12 h, child of path
    extra = _cid("sb_learningcoursetemplate", "advanced-sql-performance")  # 12 h
    items = [_item("lowskill", low), _item("highskill", high_a), _item("highskill", high_b),
             _item("medskill", med), _item("medskill", extra)]
    gaps = [{"skill": "lowskill", "priority": "low"}, {"skill": "highskill", "priority": "high"},
            {"skill": "medskill", "priority": "medium"}]
    learning, report = orchestrator.guard_learning(cid, {"items": items}, gaps)
    kept = [i["item_id"] for i in learning["items"]]
    # high first: path 36 (+0 high_b child? no, code-review is not a child) 6 -> 42; med child of path: free;
    # extra 12 -> 54 > 52 dropped; low 8 -> 50 fits.
    assert kept == [high_a, high_b, med, low]
    assert report["dropped_over_budget"] == [extra]
    assert report["kept_hours"] == 50.0 and report["budget_hours"] == 52.0


def test_guardrail_json_reaches_composer():
    f = Fake()
    generate_pdp("maya-chen", runner=f, parallel=False, openai_client=object())
    assert "GUARDRAIL_JSON" in f.inputs["pdp-composer"]


NO_ENV = {"PROJECT_CONNECTION_STRING": None, "APPLICATIONINSIGHTS_CONNECTION_STRING": None}


def test_cli_missing_project_string_exit_2(monkeypatch, capsys):
    from growthpath import config
    monkeypatch.setattr(config, "settings", lambda: NO_ENV)
    monkeypatch.setattr(orchestrator, "_openai_client", lambda: pytest.fail("must not reach Azure"))
    assert orchestrator.main(["--employee", "maya-chen"]) == 2
    assert "PROJECT_CONNECTION_STRING" in capsys.readouterr().out


def test_cli_unexpected_error_is_message_not_traceback(monkeypatch, capsys):
    from growthpath import config
    monkeypatch.setattr(config, "settings", lambda: {**NO_ENV, "PROJECT_CONNECTION_STRING": "x"})
    monkeypatch.setattr(orchestrator, "setup_tracing", lambda: None)

    def boom(*a, **k):
        raise RuntimeError("auth expired")
    monkeypatch.setattr(orchestrator, "generate_pdp", boom)
    assert orchestrator.main(["--employee", "maya-chen"]) == 1
    assert "ERROR: RuntimeError: auth expired" in capsys.readouterr().out


def test_gap_output_with_unexpected_shape_is_a_stage_error():
    f = Fake(gap={"gaps": ["system design", "sql"]})
    run = generate_pdp("maya-chen", runner=f, parallel=False, openai_client=object())
    assert "skills-gap-analyst" in run.errors and "unexpected output shape" in run.errors["skills-gap-analyst"]
    assert run.idp is None and f.calls == ["skills-gap-analyst"]


def test_non_dict_curator_items_do_not_crash():
    class F(Fake):
        def __call__(self, client, agent, text, tools):
            if agent == "learning-curator":
                return AgentRun(agent, "{}", {"items": ["junk", 5]})
            return super().__call__(client, agent, text, tools)
    run = generate_pdp("maya-chen", runner=F(), parallel=False, openai_client=object())
    assert run.idp is not None


def test_normalize_forces_contact_id_with_contact_param():
    contact = resolve_contact("maya-chen")
    draft = {"sb_individualdevelopmentplan": {}, "items": []}
    out = orchestrator.normalize_idp(draft, contact=contact)
    ref = out["sb_individualdevelopmentplan"]["sb_contactid"]
    assert ref["id"] == contact["contactid"] and ref["logicalname"] == "contact"
    draft = {"sb_individualdevelopmentplan": {"sb_contactid": {"id": "wrong"}}, "items": []}
    out = orchestrator.normalize_idp(draft, contact=contact)
    assert out["sb_individualdevelopmentplan"]["sb_contactid"]["id"] == contact["contactid"]
