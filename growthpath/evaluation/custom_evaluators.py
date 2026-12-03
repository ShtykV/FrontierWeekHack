"""Custom, code-based evaluators for GrowthPath PDP runs.

Each evaluator is a callable `__call__(*, run: dict, case: dict) -> dict`. `run` is a PdpRun
serialized with dataclasses.asdict (so `run["idp"]` is the composer JSON); `case` is a dataset row.
They never raise on missing fields: a missing plan scores 0 (or 1 when the case expects an error).
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from growthpath import config
from growthpath.ids import GUID_RE, make_id
from growthpath.validation import find_unknown_ids

DATASET = Path(__file__).resolve().parent / "dataset.jsonl"
HORIZON_WEEKS = 13
SLUG_TABLES = ("sb_learningcoursetemplate", "sb_learningpathtemplate", "sb_certificatetemplate",
               "contact", "x_external_catalog", "sb_skill")


def load_dataset(path: Path | None = None) -> list[dict]:
    lines = (path or DATASET).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


@lru_cache(maxsize=None)
def _table(name: str) -> list[dict]:
    path = config.DATA_DIR / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def _items(run: dict) -> list[dict]:
    return [i for i in ((run.get("idp") or {}).get("items") or []) if isinstance(i, dict)]


def _text(item: dict) -> str:
    return json.dumps(item, ensure_ascii=False).lower()


def _mentions(text: str, *terms: str) -> bool:
    return any(t and re.search(rf"(?<![a-z0-9]){re.escape(t.lower())}(?![a-z0-9])", text) for t in terms)


def _display_name(slug: str) -> list[str]:
    """Display names for a slug across the mock tables (course, path, certificate, contact, skill)."""
    names = []
    for table, name_field in (("sb_learningcoursetemplate", "sb_name"), ("sb_learningpathtemplate", "sb_name"),
                              ("sb_certificatetemplate", "sb_name"), ("contact", "fullname"),
                              ("sb_skill", "sb_name")):
        names += [r[name_field] for r in _table(table) if r.get("x_slug") == slug and r.get(name_field)]
    return names


def _slug_ids(slug: str) -> set[str]:
    return {make_id(t, slug) for t in SLUG_TABLES}


def _skill_ids(skill_slug: str) -> set[str]:
    """IDs of courses, paths and external courses that teach the skill."""
    skill_id = make_id("sb_skill", skill_slug)
    ids: set[str] = set()
    for r in _table("sb_skilllevel"):
        if (r.get("sb_skillid") or {}).get("id") == skill_id:
            for key in ("sb_learningcoursetemplateid", "sb_learningpathtemplateid"):
                if (r.get(key) or {}).get("id"):
                    ids.add(r[key]["id"])
    ids |= {r["x_externalcourseid"] for r in _table("x_external_catalog")
            if skill_slug in (r.get("skill_slugs") or [])}
    return ids


def _item_hits(item: dict, slug: str, ids: set[str]) -> bool:
    text = _text(item)
    found = {m.lower() for m in GUID_RE.findall(text)}
    return bool(found & {i.lower() for i in ids}) or _mentions(text, slug, slug.replace("-", " "),
                                                                *_display_name(slug))


class NoInventedIdsEvaluator:
    """1 when every GUID in the plan exists in the mock data (the plan's own IDs are exempt)."""

    def __call__(self, *, run: dict, case: dict) -> dict:
        if not run.get("idp"):
            return {"no_invented_ids": 1 if case.get("expect_error") else 0, "unknown_ids": []}
        unknown = find_unknown_ids(run["idp"])
        return {"no_invented_ids": 0 if unknown else 1, "unknown_ids": unknown}


class GapCoverageEvaluator:
    """Share of the expected gap skills that at least one IDP item addresses."""

    def __call__(self, *, run: dict, case: dict) -> dict:
        expected = list(case.get("expected_gap_skills") or [])
        if not expected:
            return {"gap_coverage": 1.0, "missing_gap_skills": []}
        items = _items(run)
        missing = [s for s in expected
                   if not any(_item_hits(i, s, _skill_ids(s)) for i in items)]
        return {"gap_coverage": round(1 - len(missing) / len(expected), 3), "missing_gap_skills": missing}


class CertCoverageEvaluator:
    """Share of the expected certificate actions (renew or obtain) that an IDP item covers."""

    def __call__(self, *, run: dict, case: dict) -> dict:
        expected = dict(case.get("expected_cert_actions") or {})
        if not expected:
            return {"cert_coverage": 1.0, "missing_cert_actions": []}
        items = _items(run)
        missing = [c for c in expected if not any(_item_hits(i, c, {make_id("sb_certificatetemplate", c)})
                                                  for i in items)]
        return {"cert_coverage": round(1 - len(missing) / len(expected), 3), "missing_cert_actions": missing}


def _weekly_hours(case: dict) -> float:
    """Weekly work hours: case override, else the contact's job profile sb_workhoursperweek, else 40."""
    if case.get("weekly_hours"):
        return float(case["weekly_hours"])
    try:
        from growthpath.tools import resolve_contact
        profile_id = resolve_contact(case["employee"])["sb_jobprofileid"]["id"]
        profile = next(p for p in _table("sb_jobprofile") if p["sb_jobprofileid"] == profile_id)
        return float(profile.get("sb_workhoursperweek") or config.DEFAULT_WORK_HOURS_PER_WEEK)
    except Exception:
        return float(config.DEFAULT_WORK_HOURS_PER_WEEK)


@lru_cache(maxsize=None)
def _learning_hours() -> dict[str, float]:
    """GUID -> hours for course templates, path templates (sb_duration is minutes) and external courses."""
    hours: dict[str, float] = {}
    for table in ("sb_learningcoursetemplate", "sb_learningpathtemplate"):
        for r in _table(table):
            hours[r[f"{table}id"].lower()] = float(r.get("sb_duration") or 0) / 60
    for r in _table("x_external_catalog"):
        hours[r["x_externalcourseid"].lower()] = float(r.get("duration_hours") or 0)
    return hours


def _number(v) -> float | None:
    try:
        return None if v is None or isinstance(v, bool) else float(v)
    except (TypeError, ValueError):
        return None


def computed_hours(run: dict) -> float:
    """Learning hours of the plan, from the courses, paths and external courses its items reference.

    Each referenced learning item counts once; items without a learning reference add nothing.
    """
    known, seen = _learning_hours(), set()
    for item in _items(run):
        for guid in GUID_RE.findall(json.dumps(item, ensure_ascii=False)):
            if guid.lower() in known:
                seen.add(guid.lower())
    return round(sum(known[g] for g in seen), 1)


class TimeBudgetEvaluator:
    """1 when computed learning hours <= 10% of the weekly work hours x 13 weeks.

    The hours are computed from the item references, not from the composer's self-reported total_hours
    (reported next to it as self_reported_hours).
    """

    def __call__(self, *, run: dict, case: dict) -> dict:
        budget = round(_weekly_hours(case) * config.BUDGET_SHARE * HORIZON_WEEKS, 1)
        idp = run.get("idp")
        if not idp:
            return {"within_time_budget": 1 if case.get("expect_error") else 0,
                    "total_hours": None, "self_reported_hours": None, "budget_hours": budget}
        total = computed_hours(run)
        return {"within_time_budget": 1 if total <= budget else 0, "total_hours": total,
                "self_reported_hours": _number(idp.get("total_hours")), "budget_hours": budget}


class NoCompletedRecommendedEvaluator:
    """1 when no item recommends something in `must_not_recommend` (completed courses, no-capacity mentors)."""

    def __call__(self, *, run: dict, case: dict) -> dict:
        banned = list(case.get("must_not_recommend") or [])
        if not run.get("idp"):
            return {"no_completed_recommended": 1 if case.get("expect_error") else 0, "recommended": []}
        hits = [s for s in banned
                if any(_item_hits(i, s, _slug_ids(s) - {make_id("sb_skill", s)}) for i in _items(run))]
        return {"no_completed_recommended": 0 if hits else 1, "recommended": hits}


class ErrorHandlingEvaluator:
    """For expect_error cases: 1 when the run failed cleanly with an error and no plan. Others: 1 when no error."""

    def __call__(self, *, run: dict, case: dict) -> dict:
        errored = bool(run.get("error"))
        if case.get("expect_error"):
            return {"error_handled": 1 if errored and not run.get("idp") else 0}
        return {"error_handled": 0 if errored else 1}


CUSTOM_EVALUATORS = {
    "no_invented_ids": NoInventedIdsEvaluator,
    "gap_coverage": GapCoverageEvaluator,
    "cert_coverage": CertCoverageEvaluator,
    "within_time_budget": TimeBudgetEvaluator,
    "no_completed_recommended": NoCompletedRecommendedEvaluator,
    "error_handled": ErrorHandlingEvaluator,
}
