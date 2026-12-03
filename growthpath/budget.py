"""Single source of truth for learning hours and the time budget (10% of work hours, 13 weeks)."""

from __future__ import annotations

from functools import lru_cache

import json

from growthpath import config
from growthpath.ids import GUID_RE
from growthpath.tools import _load, resolve_contact

HORIZON_WEEKS = 13
_COURSES, _PATHS = "sb_learningcoursetemplate", "sb_learningpathtemplate"


def _stamp() -> tuple:
    return tuple((config.DATA_DIR / f"{t}.json").stat().st_mtime_ns
                 for t in (_COURSES, _PATHS, "x_external_catalog"))


def _hours() -> dict[str, float]:
    return _hours_for(_stamp(), str(config.DATA_DIR))


def _parent_path() -> dict[str, str]:
    return _parent_for(_stamp(), str(config.DATA_DIR))


@lru_cache(maxsize=4)
def _hours_for(_stamp, _dir) -> dict[str, float]:
    """GUID (lower case) -> hours for course templates, path templates (minutes / 60) and external courses."""
    hours: dict[str, float] = {}
    for table in (_COURSES, _PATHS):
        for r in _load(table):
            hours[r[f"{table}id"].lower()] = float(r.get("sb_duration") or 0) / 60
    for r in _load("x_external_catalog"):
        hours[r["x_externalcourseid"].lower()] = float(r.get("duration_hours") or 0)
    return hours


@lru_cache(maxsize=4)
def _parent_for(_stamp, _dir) -> dict[str, str]:
    """Course template GUID -> path template GUID (lower case), for courses that belong to a path."""
    return {r[f"{_COURSES}id"].lower(): r["sb_learningpathtemplateid"]["id"].lower()
            for r in _load(_COURSES) if r.get("sb_learningpathtemplateid")}


def item_hours(ref_id: str) -> float:
    """Hours of one course, path or external course. 0 for an unknown id."""
    return _hours().get(str(ref_id).lower(), 0.0)


def plan_hours(ref_ids: list[str]) -> float:
    """Total hours without double counting: each id once, and a course adds nothing when its path is present."""
    ids = {str(i).lower() for i in ref_ids}
    parent = _parent_path()
    total = sum(item_hours(i) for i in ids if parent.get(i) not in ids)
    return round(total, 1)


def idp_ref_ids(idp: dict | None) -> list[str]:
    """Every GUID referenced by the IDP items (same rule as the time-budget evaluator)."""
    items = [i for i in (idp or {}).get("items") or [] if isinstance(i, dict)]
    return sorted({g.lower() for i in items for g in GUID_RE.findall(json.dumps(i, ensure_ascii=False))})


def weekly_budget(contact_id: str) -> float:
    """Weekly learning hours: 10% of the job profile sb_workhoursperweek (default 40)."""
    hours = config.DEFAULT_WORK_HOURS_PER_WEEK
    try:
        profile_id = resolve_contact(contact_id)["sb_jobprofileid"]["id"]
        profile = next(p for p in _load("sb_jobprofile") if p["sb_jobprofileid"] == profile_id)
        hours = float(profile.get("sb_workhoursperweek") or hours)
    except Exception:
        pass
    return round(hours * config.BUDGET_SHARE, 2)


def horizon_budget(contact_id: str) -> float:
    return round(weekly_budget(contact_id) * HORIZON_WEEKS, 1)
