"""Derive dataset expectations from the mock data, with the same semantics as the agent tools.

    python -m growthpath.evaluation.derive      # rewrites dataset.jsonl

Gaps and certificate requirements use the target profile when one is set (explicit target, else the
contact's x_targetjobprofileid), else the current profile. Held certificates that are expired or
expiring give "renew"; required certificates that are not held give "obtain".
"""

from __future__ import annotations

import json

from growthpath import tools
from growthpath.evaluation.custom_evaluators import DATASET


def _data(raw: str) -> dict:
    obj = json.loads(raw)
    return obj.get("data", obj) if isinstance(obj, dict) else obj


def derive_expectations(employee: str, target: str | None) -> dict:
    contact = tools.resolve_contact(employee)
    gaps = _data(tools.get_skill_gaps(employee, target))
    if target:
        profile_id = tools._profile_ref(target)["sb_jobprofileid"]
    else:
        profile_id = (contact.get("x_targetjobprofileid") or contact["sb_jobprofileid"])["id"]
    req = _data(tools.get_certification_requirements(profile_id))
    held = {c["template_slug"]: c for c in _data(tools.get_employee_certificates(employee))["certificates"]}
    actions = {}
    for t in req["certificate_templates"]:
        cert = held.get(t["slug"])
        if cert is None:
            actions[t["slug"]] = "obtain"
        elif cert["status"] in ("expired", "expiring"):
            actions[t["slug"]] = "renew"
    completed = [r["x_slug"].split("--")[1] for r in tools._load("sb_learningcourse")
                 if r["sb_employeeid"]["id"] == contact["contactid"] and r["statuscode"] == 108550005]
    # priority follows the gap analyst rule: a gap of 2 levels or more is high
    return {"expected_gap_skills": [g["skill_slug"] for g in gaps["gaps"]],
            "expected_high_gap_skills": [g["skill_slug"] for g in gaps["gaps"] if g["delta"] >= 2],
            "expected_cert_actions": actions, "completed_courses": completed}


# (case_id, employee, target, extra must_not_recommend, notes)
SPECS = [
    ("persona-maya-chen", "maya-chen", "senior-backend-engineer", ["liam-park"],
     "Persona: system-design 2 to 4; python-advanced completed; liam-park has no mentor capacity"),
    ("persona-daniel-okafor", "daniel-okafor", "data-engineer", [],
     "Persona: etl-pipelines has no internal course (external only); data-engineering-path covers sql and data-modeling"),
    ("persona-sofia-novak", "sofia-novak", None, [],
     "Persona: cloud-security-associate expiring 2026-12-28; kubernetes-operator expired 2026-10-15"),
    ("contact-liam-park", "liam-park", None, [], "No gaps at his level; mentor capacity 0"),
    ("contact-elena-rossi", "elena-rossi", None, [], "No gaps; manager and mentor"),
    ("contact-omar-haddad", "omar-haddad", None, [], "Contact from the mock directory"),
    ("contact-priya-nair", "priya-nair", None, [], "Contact from the mock directory"),
    ("contact-tomas-berg", "tomas-berg", None, [], "Contact from the mock directory"),
    ("contact-ana-silva", "ana-silva", None, [], "Contact from the mock directory"),
    ("contact-noah-weber", "noah-weber", None, [], "Contact from the mock directory"),
    ("contact-kenji-sato", "kenji-sato", None, [], "Contact from the mock directory"),
    ("contact-ines-costa", "ines-costa", None, [], "Contact from the mock directory"),
    ("contact-grace-adeyemi", "grace-adeyemi", "senior-backend-engineer", ["liam-park"],
     "Has an assigned mentor (omar-haddad)"),
    ("edge-no-gaps", "elena-rossi", "senior-backend-engineer", [],
     "Edge: no gaps. Plan = required template items and cert actions only; Curator and Mentor skipped"),
    ("edge-no-internal-course", "ana-silva", "data-engineer", [],
     "Edge: etl-pipelines has no internal course; expect an external catalog course"),
    ("edge-no-mentor-capacity", "grace-adeyemi", "senior-backend-engineer", ["liam-park"],
     "Edge: liam-park is the strongest system-design mentor but has capacity 0; must not be matched"),
    ("edge-expired-cert", "sofia-novak", "devops-engineer", [],
     "Edge: expired certificate (kubernetes-operator) must be renewed first"),
    ("edge-full-name", "Maya Chen", "senior-backend-engineer", ["liam-park"],
     "Edge: employee given as a full name, not a slug"),
    ("edge-uncompleted-course", "noah-weber", "qa-engineer",  [],
     "Edge: many gaps; ci-cd course is Uncompleted, mentor ana-silva has capacity"),
]


def build_dataset() -> list[dict]:
    rows = []
    for case_id, emp, target, extra, notes in SPECS:
        d = derive_expectations(emp, target)
        rows.append({"case_id": case_id, "employee": emp, "target_job_profile": target,
                     "expected_gap_skills": d["expected_gap_skills"],
                     "expected_high_gap_skills": d["expected_high_gap_skills"],
                     "expected_cert_actions": d["expected_cert_actions"],
                     "must_not_recommend": d["completed_courses"] + extra, "notes": notes})
    rows.append({"case_id": "edge-unknown-employee", "employee": "sofia-novek", "target_job_profile": None,
                 "expected_gap_skills": [], "expected_high_gap_skills": [], "expected_cert_actions": {}, "must_not_recommend": [],
                 "expect_error": True,
                 "notes": "Edge: typo in the slug; expect 'employee not found' with the valid slugs, no agent called"})
    return rows


if __name__ == "__main__":
    DATASET.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in build_dataset()), encoding="utf-8")
    print(f"wrote {DATASET}")
