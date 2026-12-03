"""Integrity tests for the generated mock HRM data."""

import json
from datetime import date

import pytest

from growthpath.config import AS_OF_DATE, DATA_DIR
from growthpath.ids import make_id

IN_PROGRESS, COMPLETED = 108550000, 108550005


def load(table):
    return json.loads((DATA_DIR / f"{table}.json").read_text(encoding="utf-8"))


def by_slug(table):
    return {r["x_slug"]: r for r in load(table)}


def pk_field(table):
    return {"x_external_catalog": "x_externalcourseid"}.get(table, f"{table}id")


def walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)


def lk_id(table, slug):
    return make_id(table, slug)


def skill_levels(**owner):
    (key, value), = owner.items()
    return [r for r in load("sb_skilllevel") if r.get(key) and r[key]["id"] == value]


def test_every_lookup_resolves():
    files = sorted(DATA_DIR.glob("*.json"))
    assert files
    ids = {}
    checked = 0
    for f in files:
        table = f.stem
        ids[table] = {r[pk_field(table)] for r in json.loads(f.read_text(encoding="utf-8"))}
    for f in files:
        for d in walk(json.loads(f.read_text(encoding="utf-8"))):
            if "id" in d and "logicalname" in d:
                checked += 1
                assert d["logicalname"] in ids, f"{f.name}: unknown table {d['logicalname']}"
                assert d["id"] in ids[d["logicalname"]], f"{f.name}: dangling {d}"
    assert checked > 100


def test_every_record_has_pk_and_slug():
    for f in DATA_DIR.glob("*.json"):
        for r in json.loads(f.read_text(encoding="utf-8")):
            assert r["x_slug"]
            assert r[pk_field(f.stem)] == make_id(f.stem, r["x_slug"])


def test_scale_counts():
    assert len(load("contact")) >= 12
    assert len(load("sb_jobprofile")) == 5
    assert len(load("sb_skill")) >= 25
    assert len(load("sb_learningpathtemplate")) >= 5
    assert len(load("sb_learningcoursetemplate")) >= 20
    assert len(load("sb_learningmoduletemplate")) >= 60
    assert len(load("x_external_catalog")) >= 40
    assert len(load("sb_certificatetemplate")) >= 10
    assert {r["x_slug"] for r in load("sb_developmentmethod")} == {
        "internal-course", "learning-path", "external-course",
        "mentoring", "certification", "on-the-job-project"}
    assert {r["x_slug"] for r in load("sb_idpobjective")} == {
        "promotion", "role-change", "onboarding", "certification-renewal"}
    assert load("sb_individualdevelopmentplanitem") == []


def level_of(rows, grade_key):
    grades = {g["sb_gradeid"]: g["sb_value"] for g in load("sb_grade")}
    return {r["sb_skillid"]["id"]: grades[r[grade_key]["id"]] for r in rows}


def skill(slug):
    return make_id("sb_skill", slug)


def actual(contact_slug):
    return level_of(skill_levels(sb_employeeid=make_id("contact", contact_slug)), "sb_actualgradeid")


def required(profile_slug):
    return level_of(skill_levels(sb_jobprofileid=make_id("sb_jobprofile", profile_slug)), "sb_requiredgradeid")


def taught_by_courses(skill_slug):
    return [r for r in load("sb_skilllevel")
            if r.get("sb_learningcoursetemplateid") and r["sb_skillid"]["id"] == skill(skill_slug)]


def test_skilllevel_has_exactly_one_owner():
    owners = ("sb_jobprofileid", "sb_employeeid", "sb_learningcoursetemplateid", "sb_learningpathtemplateid")
    for r in load("sb_skilllevel"):
        assert sum(1 for o in owners if r.get(o)) == 1, r["x_slug"]


def test_demo_facts():
    contacts = by_slug("contact")
    # Maya
    maya = contacts["maya-chen"]
    assert maya["sb_jobprofileid"]["id"] == make_id("sb_jobprofile", "middle-backend-engineer")
    assert maya["x_targetjobprofileid"]["id"] == make_id("sb_jobprofile", "senior-backend-engineer")
    a, req = actual("maya-chen"), required("senior-backend-engineer")
    gaps = [s for s in req if a.get(s, 0) < req[s]]
    assert len(gaps) >= 3
    assert a[skill("system-design")] == 2 and req[skill("system-design")] == 4
    courses = {r["sb_learningcoursetemplateid"]["id"]: r
               for r in load("sb_learningcourse") if r["sb_employeeid"]["id"] == maya["contactid"]}
    assert courses[make_id("sb_learningcoursetemplate", "python-advanced")]["statuscode"] == COMPLETED
    dsf = courses[make_id("sb_learningcoursetemplate", "distributed-systems-fundamentals")]
    assert dsf["statuscode"] == IN_PROGRESS and dsf["sb_progresspercentage"] == 40
    # Daniel
    daniel = contacts["daniel-okafor"]
    assert daniel["sb_jobprofileid"]["id"] == make_id("sb_jobprofile", "qa-engineer")
    assert daniel["x_targetjobprofileid"]["id"] == make_id("sb_jobprofile", "data-engineer")
    a, req = actual("daniel-okafor"), required("data-engineer")
    for s, have, need in (("sql", 2, 4), ("data-modeling", 1, 3), ("etl-pipelines", 0, 3)):
        assert a.get(skill(s), 0) == have and req[skill(s)] == need
    assert taught_by_courses("etl-pipelines") == []
    path = make_id("sb_learningpathtemplate", "data-engineering-path")
    taught = {r["sb_skillid"]["id"] for r in skill_levels(sb_learningpathtemplateid=path)}
    assert {skill("sql"), skill("data-modeling")} <= taught
    # Sofia
    sofia = contacts["sofia-novak"]
    assert sofia["sb_jobprofileid"]["id"] == make_id("sb_jobprofile", "devops-engineer")
    assert sofia["x_targetjobprofileid"] is None
    certs = {r["sb_certificatetemplateid"]["id"]: r for r in load("sb_certificate")
             if r["sb_contactid"]["id"] == sofia["contactid"]}
    csa = make_id("sb_certificatetemplate", "cloud-security-associate")
    kop = make_id("sb_certificatetemplate", "kubernetes-operator")
    assert certs[csa]["sb_expirationdate"][:10] == "2026-12-28"
    assert certs[kop]["sb_expirationdate"][:10] == "2026-10-15"
    req_rec = next(r for r in load("x_certification_requirements")
                   if r["sb_jobprofileid"]["id"] == make_id("sb_jobprofile", "devops-engineer"))
    assert {t["id"] for t in req_rec["certificate_templates"]} >= {csa, kop}
    # Mentors
    mentors = [c for c in contacts.values()
               if actual(c["x_slug"]).get(skill("system-design"), 0) >= 4 and c["x_mentorcapacity"] >= 1]
    assert len(mentors) >= 2
    liam = contacts["liam-park"]
    assert actual("liam-park")[skill("system-design")] == 5 and liam["x_mentorcapacity"] == 0
    # External catalog
    for s in ("system-design", "sql", "data-modeling", "etl-pipelines"):
        assert any(s in r["skill_slugs"] for r in load("x_external_catalog")), s
    for r in load("x_external_catalog"):
        assert r["url"].startswith("https://example.com/")


def test_cert_dates():
    expiring = expired = 0
    for c in load("sb_certificate"):
        if c.get("sb_perpetual"):
            continue
        delta = (date.fromisoformat(c["sb_expirationdate"][:10]) - AS_OF_DATE).days
        expiring += 0 <= delta <= 60
        expired += delta < 0
    assert expiring >= 3
    assert expired >= 1


def test_every_contact_has_learning_history():
    have = {r["sb_employeeid"]["id"] for r in load("sb_learningcourse")}
    for c in load("contact"):
        assert c["contactid"] in have, c["x_slug"]


def test_idp_template_per_job_profile():
    templates = load("sb_individualdevelopmentplantemplate")
    items = load("sb_individualdevelopmentplanitemtemplate")
    for jp in load("sb_jobprofile"):
        mine = [t for t in templates if t["sb_jobprofileid"]["id"] == jp["sb_jobprofileid"]]
        assert len(mine) == 1
        its = [i for i in items if i["sb_idptemplateid"]["id"] == mine[0]["sb_individualdevelopmentplantemplateid"]]
        assert len(its) >= 2
        assert any(i["sb_isrequired"] is True for i in its)
