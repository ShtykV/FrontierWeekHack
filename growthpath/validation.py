"""Validation of agent output against the mock data."""

import json
from datetime import date

from growthpath import config
from growthpath.ids import GUID_RE

OWN_ID_KEYS = ("sb_individualdevelopmentplanid", "sb_individualdevelopmentplanitemid")
TEMPLATE_FILE = "sb_individualdevelopmentplantemplate.json"
ITEM_TEMPLATE_FILE = "sb_individualdevelopmentplanitemtemplate.json"


def _load(name: str) -> list[dict]:
    path = config.DATA_DIR / name
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def known_ids() -> set[str]:
    ids: set[str] = set()
    for path in config.DATA_DIR.glob("*.json"):
        rows = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(rows, list):
            continue
        keys = (f"{path.stem}id", "x_externalcourseid")
        for row in rows:
            if isinstance(row, dict):
                ids.update(str(row[k]) for k in keys if row.get(k))
    return ids


def find_unknown_ids(obj) -> list[str]:
    known = {i.lower() for i in known_ids()}
    unknown: list[str] = []

    def walk(node, key=None):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, k)
        elif isinstance(node, list):
            for v in node:
                walk(v, key)
        elif isinstance(node, str) and key not in OWN_ID_KEYS:
            for m in GUID_RE.findall(node):
                if m.lower() not in known and m not in unknown:
                    unknown.append(m)

    walk(obj)
    return unknown


def _required_item_templates(contact_id: str) -> list[str]:
    contact = next((c for c in _load("contact.json") if c.get("contactid") == contact_id), None)
    jp = ((contact or {}).get("sb_jobprofileid") or {}).get("id")
    if not jp:
        return []
    tpl_ids = {t["sb_individualdevelopmentplantemplateid"] for t in _load(TEMPLATE_FILE)
               if (t.get("sb_jobprofileid") or {}).get("id") == jp}
    return [i["sb_individualdevelopmentplanitemtemplateid"] for i in _load(ITEM_TEMPLATE_FILE)
            if i.get("sb_isrequired") and (i.get("sb_idptemplateid") or {}).get("id") in tpl_ids]


def validate_idp_draft(draft: dict, contact_id: str) -> list[str]:
    errors: list[str] = []
    plan = draft.get("sb_individualdevelopmentplan") or {}
    items = draft.get("items") or []

    if plan.get("statuscode") != 1:
        errors.append(f"plan statuscode must be 1 (Draft), got {plan.get('statuscode')!r}")
    if not items:
        errors.append("items must not be empty")
    try:
        days = (date.fromisoformat(plan["sb_enddate"]) - date.fromisoformat(plan["sb_startdate"])).days
        if days != config.HORIZON_DAYS:
            errors.append(f"sb_enddate - sb_startdate must be {config.HORIZON_DAYS} days, got {days}")
    except (KeyError, TypeError, ValueError):
        errors.append("sb_startdate and sb_enddate must be ISO dates (YYYY-MM-DD)")
    for n, item in enumerate(items):
        if item.get("statuscode") != 1:
            errors.append(f"item {n} statuscode must be 1 (Not started), got {item.get('statuscode')!r}")
    present = {i.get("x_itemtemplateid") for i in items}
    for tid in _required_item_templates(contact_id):
        if tid not in present:
            errors.append(f"required item template missing: {tid}")
    if (plan.get("sb_contactid") or {}).get("id") != contact_id:
        errors.append("sb_contactid.id does not match the requested contact")
    for uid in find_unknown_ids(draft):
        errors.append(f"unknown id: {uid}")
    return errors
