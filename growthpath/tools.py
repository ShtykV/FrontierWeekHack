"""Function tools the Foundry agents call. They run locally over the mock Dataverse data.

Every tool returns a JSON string and returns {"error": ...} on bad input (never raises).
TOOLS maps name -> function, TOOL_SCHEMAS maps name -> JSON-schema `parameters` object,
TOOL_DESCRIPTIONS maps name -> short description (for FunctionTool(description=...)).
"""

import inspect
import json
from datetime import date

from growthpath import config
from growthpath.ids import GUID_RE
from growthpath.runtime import ToolFn

_COMPLETED, _IN_PROGRESS, _ASSIGNED, _UNCOMPLETED = 108550005, 108550000, 108550001, 108550002
_STATUS = {_COMPLETED: "Completed", _IN_PROGRESS: "In Progress", _ASSIGNED: "Assigned",
           _UNCOMPLETED: "Uncompleted"}

_cache: dict = {}


def _load(table: str) -> list[dict]:
    path = config.DATA_DIR / f"{table}.json"
    key = (str(path), path.stat().st_mtime_ns)
    if key not in _cache:
        _cache[key] = json.loads(path.read_text(encoding="utf-8"))
    return _cache[key]


def _pk(table: str) -> str:
    return f"{table}id"


def _find(table: str, ref: str | None) -> dict | None:
    """Find a record by GUID or x_slug."""
    if not ref:
        return None
    ref = str(ref).strip()
    key = _pk(table) if GUID_RE.fullmatch(ref) else "x_slug"
    ref = ref.lower() if key == _pk(table) else ref
    return next((r for r in _load(table) if str(r.get(key, "")).lower() == ref.lower()), None)


def _lid(rec: dict, field: str) -> str | None:
    v = rec.get(field)
    return v["id"] if v else None


def _by_id(table: str) -> dict[str, dict]:
    return {r[_pk(table)]: r for r in _load(table)}


def resolve_contact(ref: str) -> dict:
    """Resolve a contact by slug, GUID or full name. Raises LookupError listing valid slugs."""
    contacts = _load("contact")
    r = ("" if ref is None else str(ref)).strip().lower()
    for c in contacts:
        if r in (c["x_slug"].lower(), c[_pk("contact")].lower(), c["fullname"].lower()):
            return c
    valid = ", ".join(c["x_slug"] for c in contacts)
    raise LookupError(f"employee not found: {ref!r}. Valid employees: {valid}")


def _ok(data) -> str:
    return json.dumps(data, ensure_ascii=False)


def _err(msg) -> str:
    return json.dumps({"error": str(msg)}, ensure_ascii=False)


def _safe(fn):
    """Turn LookupError/ValueError into error JSON; the tool never raises."""
    def wrapper(*a, **kw):
        try:
            return _ok(fn(*a, **kw))
        except LookupError as e:
            return _err(e.args[0] if e.args else repr(e))
        except Exception as e:  # never raise into the agent runtime
            return _err(f"{type(e).__name__}: {e}")
    wrapper.__name__, wrapper.__doc__ = fn.__name__, fn.__doc__
    wrapper.__signature__ = inspect.signature(fn)
    return wrapper


# ---------------------------------------------------------------- helpers
def _grade_values() -> dict[str, int]:
    return {g[_pk("sb_grade")]: g["sb_value"] for g in _load("sb_grade")}


def _skill_ref(ref: str) -> dict:
    s = _find("sb_skill", ref)
    if s is None:
        valid = ", ".join(x["x_slug"] for x in _load("sb_skill"))
        raise LookupError(f"skill not found: {ref!r}. Valid skills: {valid}")
    return s


def _profile_ref(ref: str) -> dict:
    p = _find("sb_jobprofile", ref)
    if p is None:
        valid = ", ".join(x["x_slug"] for x in _load("sb_jobprofile"))
        raise LookupError(f"job profile not found: {ref!r}. Valid job profiles: {valid}")
    return p


def _levels(owner_field: str, owner_id: str, grade_field: str) -> dict[str, int]:
    """skill_id -> level for one owner (job profile, employee, course or path template)."""
    gv = _grade_values()
    out: dict[str, int] = {}
    for r in _load("sb_skilllevel"):
        if _lid(r, owner_field) == owner_id and r.get(grade_field):
            out[_lid(r, "sb_skillid")] = gv[_lid(r, grade_field)]
    return out


def _actual(contact: dict) -> dict[str, int]:
    return _levels("sb_employeeid", contact[_pk("contact")], "sb_actualgradeid")


def _required(profile_id: str) -> dict[str, int]:
    return _levels("sb_jobprofileid", profile_id, "sb_requiredgradeid")


def _lookup_view(lk: dict | None, table: str) -> dict | None:
    if not lk:
        return None
    rec = _by_id(table).get(lk["id"])
    return {"id": lk["id"], "slug": rec["x_slug"] if rec else None, "name": lk["name"]}


def _gaps(contact: dict, profile_id: str) -> list[dict]:
    actual, req = _actual(contact), _required(profile_id)
    skills = _by_id("sb_skill")
    gaps = []
    for sk, need in req.items():
        cur = actual.get(sk, 0)
        if need > cur:
            gaps.append({"skill_id": sk, "skill_slug": skills[sk]["x_slug"], "skill": skills[sk]["sb_name"],
                         "current_level": cur, "required_level": need, "delta": need - cur})
    gaps.sort(key=lambda g: (-g["delta"], g["skill_slug"]))
    return gaps


def _history(contact: dict) -> list[dict]:
    cid = contact[_pk("contact")]
    out = []
    for table, kind, tpl_field, tpl_table in (
            ("sb_learningcourse", "course", "sb_learningcoursetemplateid", "sb_learningcoursetemplate"),
            ("sb_learningpath", "path", "sb_learningpathtemplateid", "sb_learningpathtemplate")):
        tpls = _by_id(tpl_table)
        for r in _load(table):
            if _lid(r, "sb_employeeid") != cid:
                continue
            tpl = tpls[_lid(r, tpl_field)]
            deadline = (r.get("sb_enddate") or "")[:10] or None
            done = (r.get("sb_completiondate") or "")[:10] or None
            overdue = bool(r["statuscode"] != _COMPLETED and deadline
                           and date.fromisoformat(deadline) < config.AS_OF_DATE)
            out.append({"template_id": tpl[_pk(tpl_table)], "template_slug": tpl["x_slug"], "kind": kind,
                        "name": r["sb_name"], "status": _STATUS.get(r["statuscode"], str(r["statuscode"])),
                        "progress": r.get("sb_progresspercentage"), "completion_date": done,
                        "deadline": deadline, "overdue": overdue})
    return out


# ---------------------------------------------------------------- tools
@_safe
def get_employee_profile(employee: str) -> dict:
    c = resolve_contact(employee)
    skills = _by_id("sb_skill")
    actual = [{"skill_id": sk, "skill_slug": skills[sk]["x_slug"], "skill": skills[sk]["sb_name"], "level": lv}
              for sk, lv in _actual(c).items()]
    mentor = c.get("sb_mentorid")
    return {
        "contact": {"id": c[_pk("contact")], "slug": c["x_slug"], "fullname": c["fullname"],
                    "jobtitle": c["jobtitle"], "years": c.get("sb_employmentdurationyears"),
                    "timezone": c.get("x_timezone"), "mentor_capacity": c.get("x_mentorcapacity", 0),
                    "manager": _lookup_view(c.get("sb_functionalmanagerid"), "contact")},
        "current_job_profile": _lookup_view(c.get("sb_jobprofileid"), "sb_jobprofile"),
        "target_job_profile": _lookup_view(c.get("x_targetjobprofileid"), "sb_jobprofile"),
        "skills": actual,
        "learning_history": _history(c),
        "mentor": _lookup_view(mentor, "contact"),
    }


@_safe
def get_skill_gaps(employee: str, target_job_profile_id: str | None = None) -> dict:
    c = resolve_contact(employee)
    if target_job_profile_id:
        profile = _profile_ref(target_job_profile_id)
    else:
        lk = c.get("x_targetjobprofileid") or c.get("sb_jobprofileid")
        profile = _by_id("sb_jobprofile")[lk["id"]]
    return {"employee": c["x_slug"], "job_profile_id": profile[_pk("sb_jobprofile")],
            "job_profile": profile["sb_name"], "gaps": _gaps(c, profile[_pk("sb_jobprofile")])}


@_safe
def get_idp_template(job_profile_id: str) -> dict:
    p = _profile_ref(job_profile_id)
    pid = p[_pk("sb_jobprofile")]
    tpl = next((t for t in _load("sb_individualdevelopmentplantemplate")
                if _lid(t, "sb_jobprofileid") == pid), None)
    if tpl is None:
        raise LookupError(f"no IDP template for job profile {p['x_slug']}")
    tid = tpl[_pk("sb_individualdevelopmentplantemplate")]
    items = [{"id": i[_pk("sb_individualdevelopmentplanitemtemplate")], "name": i["sb_name"],
              "method": i["sb_developmentmethodid"]["name"],
              "x_itemtemplateid": i[_pk("sb_individualdevelopmentplanitemtemplate")],
              "sb_developmentmethodid": i["sb_developmentmethodid"], "duration_days": i["sb_durationdays"],
              "start_offset_days": i["sb_startdateoffsetdays"], "required": i["sb_isrequired"]}
             for i in _load("sb_individualdevelopmentplanitemtemplate") if _lid(i, "sb_idptemplateid") == tid]
    methods = [{"id": m[_pk("sb_developmentmethod")], "logicalname": "sb_developmentmethod",
                "name": m["sb_name"], "slug": m["x_slug"]} for m in _load("sb_developmentmethod")]
    return {"template": {"id": tid, "name": tpl["sb_name"], "job_profile_id": pid,
                         "objective": tpl["sb_idpobjectiveid"]["name"],
                         "sb_idpobjectiveid": tpl["sb_idpobjectiveid"]},
            "items": items, "development_methods": methods}


@_safe
def find_internal_learning(employee: str, skill_ids: list[str]) -> dict:
    c = resolve_contact(employee)
    wanted = {_skill_ref(s)[_pk("sb_skill")] for s in skill_ids}
    skills = _by_id("sb_skill")
    hist = {(h["kind"], h["template_id"]): h for h in _history(c)}
    items = []
    for kind, tpl_table, owner in (("course", "sb_learningcoursetemplate", "sb_learningcoursetemplateid"),
                                   ("path", "sb_learningpathtemplate", "sb_learningpathtemplateid")):
        taught: dict[str, dict[str, int]] = {}
        for r in _load("sb_skilllevel"):
            tid, sk = _lid(r, owner), _lid(r, "sb_skillid")
            if tid and sk in wanted:
                taught.setdefault(tid, {})[sk] = _grade_values()[_lid(r, "sb_requiredgradeid")]
        for t in _load(tpl_table):
            tid = t[_pk(tpl_table)]
            if tid not in taught:
                continue
            h = hist.get((kind, tid))
            status = h["status"] if h else None
            items.append({
                "template_id": tid, "slug": t["x_slug"], "kind": kind, "name": t["sb_name"],
                "skills_covered": sorted(skills[s]["x_slug"] for s in taught[tid]),
                "skill_ids": sorted(taught[tid]),
                "levels_reached": {skills[s]["x_slug"]: lv for s, lv in taught[tid].items()},
                "duration": t["sb_duration"], "duration_hours": round(t["sb_duration"] / 60, 1),
                "history_status": status, "progress": h["progress"] if h else None,
                "exclude": status == "Completed"})
    items.sort(key=lambda i: (-len(i["skills_covered"]), i["kind"] != "path", i["name"]))
    return {"items": items}


@_safe
def search_external_catalog(skill_slugs: list[str], max_results: int = 5) -> dict:
    wanted = {_skill_ref(s)["x_slug"] for s in skill_slugs}
    hits = [{"id": r["x_externalcourseid"], "slug": r["x_slug"], "title": r["title"], "provider": r["provider"],
             "skills": r["skill_slugs"], "level": r["level"], "duration_hours": r["duration_hours"],
             "cost_usd": r["cost_usd"], "url": r["url"]}
            for r in _load("x_external_catalog") if wanted & set(r["skill_slugs"])]
    hits.sort(key=lambda r: (-len(wanted & set(r["skills"])), r["level"], r["cost_usd"]))
    return {"results": hits[:max(int(max_results), 0)]}


@_safe
def find_mentors(employee: str, skill_ids: list[str], target_job_profile_id: str | None = None) -> dict:
    c = resolve_contact(employee)
    me = c[_pk("contact")]
    skills = _by_id("sb_skill")
    if target_job_profile_id:
        profile_id = _profile_ref(target_job_profile_id)[_pk("sb_jobprofile")]
    else:
        lk = c.get("x_targetjobprofileid") or c.get("sb_jobprofileid")
        profile_id = lk["id"] if lk else None
    required = _required(profile_id) if profile_id else {}
    mentors = []
    for sk_ref in skill_ids:
        sk = _skill_ref(sk_ref)[_pk("sb_skill")]
        need = required.get(sk, 1)
        for o in _load("contact"):
            oid = o[_pk("contact")]
            if oid == me or o.get("x_mentorcapacity", 0) <= 0:
                continue
            lvl = _actual(o).get(sk, 0)
            if lvl >= need:
                mentors.append({"contact_id": oid, "slug": o["x_slug"], "name": o["fullname"],
                                "jobtitle": o["jobtitle"], "skill_id": sk, "skill_slug": skills[sk]["x_slug"],
                                "skill": skills[sk]["sb_name"], "level": lvl, "required_level": need,
                                "capacity": o["x_mentorcapacity"], "timezone": o.get("x_timezone"),
                                "same_timezone": o.get("x_timezone") == c.get("x_timezone")})
    mentors.sort(key=lambda m: (-m["level"], not m["same_timezone"], m["name"]))
    return {"mentors": mentors}


@_safe
def get_employee_certificates(employee: str) -> dict:
    c = resolve_contact(employee)
    tpls = _by_id("sb_certificatetemplate")
    out = []
    for r in _load("sb_certificate"):
        if _lid(r, "sb_contactid") != c[_pk("contact")]:
            continue
        tpl = tpls[_lid(r, "sb_certificatetemplateid")]
        exp = (r.get("sb_expirationdate") or "")[:10] or None
        if r.get("sb_perpetual") or not exp:
            status, days = "perpetual", None
        else:
            days = (date.fromisoformat(exp) - config.AS_OF_DATE).days
            status = ("expired" if days < 0 else
                      "expiring" if days <= config.EXPIRY_WINDOW_DAYS else "valid")
        out.append({"certificate_id": r[_pk("sb_certificate")], "template_id": tpl[_pk("sb_certificatetemplate")],
                    "template_slug": tpl["x_slug"], "name": r["sb_name"], "issuer": r["sb_issuedbyid"]["name"],
                    "issued": (r.get("sb_dateofissue") or "")[:10] or None, "expires": exp,
                    "status": status, "days_left": days})
    return {"employee": c["x_slug"], "certificates": out}


@_safe
def get_certification_requirements(job_profile_id: str) -> dict:
    p = _profile_ref(job_profile_id)
    pid = p[_pk("sb_jobprofile")]
    req = next((r for r in _load("x_certification_requirements") if _lid(r, "sb_jobprofileid") == pid), None)
    tpls = _by_id("sb_certificatetemplate")
    templates = []
    for lk in (req["certificate_templates"] if req else []):
        t = tpls[lk["id"]]
        templates.append({"id": lk["id"], "slug": t["x_slug"], "name": t["sb_name"],
                          "issuer": t["sb_issuedbyid"]["name"], "perpetual": t["sb_perpetual"],
                          "validity_months": t["sb_validityperiodmonth"]})
    return {"job_profile_id": pid, "job_profile": p["sb_name"], "certificate_templates": templates}


# ---------------------------------------------------------------- registry
TOOLS: dict[str, ToolFn] = {
    f.__name__: f for f in (
        get_employee_profile, get_skill_gaps, get_idp_template, find_internal_learning,
        search_external_catalog, find_mentors, get_employee_certificates, get_certification_requirements)
}


def _schema(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


_EMP = {"type": "string", "description": "Employee slug (e.g. 'maya-chen'), GUID or full name"}
_JP = {"type": "string", "description": "Job profile slug (e.g. 'data-engineer') or GUID"}
_SKILLS = {"type": "array", "items": {"type": "string"}, "description": "Skill GUIDs or slugs"}

TOOL_SCHEMAS: dict[str, dict] = {
    "get_employee_profile": _schema({"employee": _EMP}, ["employee"]),
    "get_skill_gaps": _schema({"employee": _EMP, "target_job_profile_id": {
        **_JP, "description": "Optional target job profile; defaults to the employee target, else current profile"}},
        ["employee"]),
    "get_idp_template": _schema({"job_profile_id": _JP}, ["job_profile_id"]),
    "find_internal_learning": _schema({"employee": _EMP, "skill_ids": _SKILLS}, ["employee", "skill_ids"]),
    "search_external_catalog": _schema({
        "skill_slugs": {"type": "array", "items": {"type": "string"}, "description": "Skill slugs"},
        "max_results": {"type": "integer", "description": "Maximum results (default 5)"}}, ["skill_slugs"]),
    "find_mentors": _schema({"employee": _EMP, "skill_ids": _SKILLS, "target_job_profile_id": {
        **_JP, "description": "Optional target job profile; defaults to the employee target, else current profile"}},
        ["employee", "skill_ids"]),
    "get_employee_certificates": _schema({"employee": _EMP}, ["employee"]),
    "get_certification_requirements": _schema({"job_profile_id": _JP}, ["job_profile_id"]),
}

TOOL_DESCRIPTIONS: dict[str, str] = {
    "get_employee_profile": "Get an employee profile: contact, current and target job profile, actual skill levels, learning history and mentor.",
    "get_skill_gaps": "List skill gaps (delta > 0) between actual levels and the target job profile, largest first.",
    "get_idp_template": "Get the IDP template (with objective lookup), its item templates (with x_itemtemplateid and method lookup) and the list of development methods for a job profile.",
    "find_internal_learning": "Find internal course and path templates that teach the given skills, with this employee's history status. Completed ones have exclude=true.",
    "search_external_catalog": "Search the external course catalog by skill slugs.",
    "find_mentors": "Find colleagues with spare mentor capacity whose level meets the required level for the given skills.",
    "get_employee_certificates": "List the employee's certificates with status (valid, expiring, expired, perpetual) and days_left.",
    "get_certification_requirements": "List the certificate templates required for a job profile.",
}
