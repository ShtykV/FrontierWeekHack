import inspect
import json

import pytest

from growthpath import tools
from growthpath.ids import make_id


def call(name, **kw):
    return json.loads(tools.TOOLS[name](**kw))


def sid(slug):
    return make_id("sb_skill", slug)


def slugs(items, key="skill_slug"):
    return {i[key] for i in items}


def test_resolve_contact_by_slug_name_guid():
    c = tools.resolve_contact("maya-chen")
    assert c["fullname"] == "Maya Chen"
    assert tools.resolve_contact("Maya Chen")["x_slug"] == "maya-chen"
    assert tools.resolve_contact(c["contactid"])["x_slug"] == "maya-chen"


def test_resolve_contact_unknown():
    with pytest.raises(LookupError, match="maya-chen"):
        tools.resolve_contact("maya-chn")


def test_gaps_maya():
    gaps = call("get_skill_gaps", employee="maya-chen")["gaps"]
    assert len(gaps) >= 3
    sd = next(g for g in gaps if g["skill_slug"] == "system-design")
    assert (sd["current_level"], sd["required_level"], sd["delta"]) == (2, 4, 2)
    assert sd["skill_id"] == sid("system-design")
    deltas = [g["delta"] for g in gaps]
    assert deltas == sorted(deltas, reverse=True) and min(deltas) > 0


def test_gaps_daniel_includes_etl_zero():
    gaps = call("get_skill_gaps", employee="daniel-okafor")["gaps"]
    etl = next(g for g in gaps if g["skill_slug"] == "etl-pipelines")
    assert (etl["current_level"], etl["required_level"]) == (0, 3)
    sql = next(g for g in gaps if g["skill_slug"] == "sql")
    assert (sql["current_level"], sql["required_level"]) == (2, 4)


def test_gaps_explicit_target_and_no_target():
    gaps = call("get_skill_gaps", employee="sofia-novak")["gaps"]
    assert gaps  # falls back to current profile
    t = make_id("sb_jobprofile", "data-engineer")
    assert call("get_skill_gaps", employee="maya-chen", target_job_profile_id=t)["gaps"]


def test_internal_learning_excludes_completed():
    skills = [sid("python"), sid("distributed-systems")]
    res = call("find_internal_learning", employee="maya-chen", skill_ids=skills)["items"]
    by = {r["slug"]: r for r in res}
    assert by["python-advanced"]["exclude"] is True
    assert by["distributed-systems-fundamentals"]["progress"] == 40
    assert by["distributed-systems-fundamentals"]["exclude"] is False


def test_internal_learning_no_etl():
    res = call("find_internal_learning", employee="daniel-okafor", skill_ids=[sid("etl-pipelines")])
    assert res["items"] == []


def test_path_covers_two_gaps():
    res = call("find_internal_learning", employee="daniel-okafor",
               skill_ids=[sid("sql"), sid("data-modeling")])["items"]
    path = next(r for r in res if r["slug"] == "data-engineering-path")
    assert path["kind"] == "path"
    assert {"sql", "data-modeling"} <= set(path["skills_covered"])
    assert path["duration"] > 0


def test_external_catalog_etl():
    res = call("search_external_catalog", skill_slugs=["etl-pipelines"])["results"]
    assert len(res) >= 1
    assert len(call("search_external_catalog", skill_slugs=["etl-pipelines"], max_results=1)["results"]) == 1


def test_mentors_skip_zero_capacity():
    res = call("find_mentors", employee="maya-chen", skill_ids=[sid("system-design")])["mentors"]
    names = {m["slug"] for m in res}
    assert "liam-park" not in names and "maya-chen" not in names
    assert len(res) >= 2
    assert all(m["level"] >= m["required_level"] for m in res)
    levels = [m["level"] for m in res]
    assert levels == sorted(levels, reverse=True)


def test_cert_status_sofia():
    certs = call("get_employee_certificates", employee="sofia-novak")["certificates"]
    by = {c["template_slug"]: c for c in certs}
    assert by["cloud-security-associate"]["status"] == "expiring"
    assert by["cloud-security-associate"]["days_left"] == 25
    assert by["kubernetes-operator"]["status"] == "expired"
    assert by["contoso-cloud-practitioner"]["status"] == "valid"
    maya = call("get_employee_certificates", employee="maya-chen")["certificates"]
    assert maya[0]["status"] == "perpetual" and maya[0]["days_left"] is None


def test_certification_requirements_devops():
    res = call("get_certification_requirements", job_profile_id="devops-engineer")
    assert {t["slug"] for t in res["certificate_templates"]} == {"cloud-security-associate", "kubernetes-operator"}


def test_profile_and_template():
    p = call("get_employee_profile", employee="maya-chen")
    assert p["target_job_profile"]["name"] == "Senior Backend Engineer"
    hist = {h["name"]: h for h in p["learning_history"]}
    assert hist["Python Advanced"]["status"] == "Completed"
    assert hist["Distributed Systems Fundamentals"]["progress"] == 40
    s = call("get_employee_profile", employee="sofia-novak")
    assert s["target_job_profile"] is None
    t = call("get_idp_template", job_profile_id=make_id("sb_jobprofile", "devops-engineer"))
    assert len(t["items"]) == 3


def test_tool_schemas_match_functions():
    assert set(tools.TOOLS) == set(tools.TOOL_SCHEMAS) == set(tools.TOOL_DESCRIPTIONS)
    for name, fn in tools.TOOLS.items():
        schema = tools.TOOL_SCHEMAS[name]
        params = inspect.signature(fn).parameters
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) <= set(params)
        assert set(schema["properties"]) == set(params)


def test_tools_return_error_json_for_unknown_employee():
    for name, kw in [("get_employee_profile", {}), ("get_skill_gaps", {}),
                     ("find_internal_learning", {"skill_ids": []}), ("find_mentors", {"skill_ids": []}),
                     ("get_employee_certificates", {})]:
        res = json.loads(tools.TOOLS[name](employee="nobody", **kw))
        assert "error" in res and "maya-chen" in res["error"]
    assert "error" in call("get_idp_template", job_profile_id="nope")
    assert "error" in call("get_certification_requirements", job_profile_id="nope")


def test_non_string_employee_returns_error():
    res = json.loads(tools.TOOLS["get_employee_profile"](employee=123))
    assert "error" in res


def test_unexpected_exception_returns_error(monkeypatch):
    def boom(table):
        raise OSError("disk gone")
    monkeypatch.setattr(tools, "_load", boom)
    res = json.loads(tools.TOOLS["get_idp_template"](job_profile_id="devops-engineer"))
    assert res["error"].startswith("OSError: disk gone")


def test_mentors_explicit_target_profile():
    t = make_id("sb_jobprofile", "senior-backend-engineer")
    res = call("find_mentors", employee="daniel-okafor", skill_ids=[sid("system-design")],
               target_job_profile_id=t)["mentors"]
    assert res and all(m["required_level"] == 4 for m in res)


def test_idp_template_has_method_lookups_and_objective():
    t = call("get_idp_template", job_profile_id=make_id("sb_jobprofile", "devops-engineer"))
    assert t["template"]["sb_idpobjectiveid"]["id"]
    for i in t["items"]:
        assert i["x_itemtemplateid"] == i["id"]
        assert i["sb_developmentmethodid"]["logicalname"] == "sb_developmentmethod"
    slugs = {m["slug"] for m in t["development_methods"]}
    assert {"internal-course", "learning-path", "external-course", "mentoring", "certification",
            "on-the-job-project"} <= slugs
