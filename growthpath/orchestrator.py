"""PDP orchestrator: gap analyst -> (curator, mentor, guardian) -> composer -> validation."""

import argparse
import contextvars
import json
import copy
import re
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from growthpath import budget, config
from growthpath.ids import GUID_RE
from growthpath.runtime import AgentRun, StageError, run_agent, stage_error
from growthpath.tools import TOOLS, _history, get_idp_template, resolve_contact
from growthpath.tracing import current_trace_id, setup_tracing, stage_span
from growthpath.validation import known_ids, validate_idp_draft

GAP, CURATOR, MENTOR, GUARDIAN, COMPOSER = (
    "skills-gap-analyst", "learning-curator", "mentor-matcher",
    "certification-guardian", "pdp-composer")

# Each agent gets only the tools it needs (file_search for the library is an agent-side tool).
AGENT_TOOLS = {
    GAP: ("get_employee_profile", "get_skill_gaps"),
    CURATOR: ("find_internal_learning", "search_external_catalog"),
    MENTOR: ("find_mentors",),
    GUARDIAN: ("get_employee_certificates", "get_certification_requirements"),
    COMPOSER: (),
}
STAGE_SPANS = {GAP: "gap_analysis", CURATOR: "curation", MENTOR: "mentor_match",
               GUARDIAN: "cert_check", COMPOSER: "compose"}
_FENCE_RE = re.compile(r"```json\s*.*?```", re.DOTALL | re.IGNORECASE)


@dataclass
class PdpRun:
    contact_id: str
    target_job_profile_id: str | None
    stages: dict[str, AgentRun | None] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)
    idp: dict | None = None
    markdown: str = ""
    validation_errors: list[str] = field(default_factory=list)
    trace_id: str | None = None
    created_at: str = ""


def _tools_for(agent: str) -> dict:
    return {n: TOOLS[n] for n in AGENT_TOOLS[agent]}


def _markdown(text: str) -> str:
    """Text after the last fenced JSON block (the whole text if there is none)."""
    last = None
    for last in _FENCE_RE.finditer(text or ""):
        pass
    return (text[last.end():] if last else (text or "")).strip()


def _block(label: str, value) -> str:
    return f"{label}: {value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)}"


def _set_stage_attrs(span, run: AgentRun) -> None:
    span.set_attribute("growthpath.latency_ms", run.latency_ms)
    span.set_attribute("growthpath.tokens", run.tokens)
    span.set_attribute("growthpath.json_retry", run.json_retry)
    span.set_attribute("growthpath.tool_call_count", len(run.tool_calls))
    span.set_attribute("growthpath.citation_count", len(run.citations))

PLAN_ID, ITEM_ID = "sb_individualdevelopmentplanid", "sb_individualdevelopmentplanitemid"


def normalize_idp(idp: dict, *, existing: dict | None = None, contact: dict | None = None,
                  _count: list | None = None) -> dict:
    """Return a copy of an IDP draft where dates, ids, status codes and the contact lookup are owned by code.

    With contact (the resolved contact row) sb_contactid.id is forced to that contact."""
    out = copy.deepcopy(idp)
    changed = 0

    def put(obj: dict, key: str, value) -> None:
        nonlocal changed
        if obj.get(key) != value:
            changed += 1
        obj[key] = value

    known = {i.lower() for i in known_ids()}

    def usable(value) -> bool:
        return isinstance(value, str) and bool(GUID_RE.fullmatch(value)) and value.lower() not in known

    plan = out.get("sb_individualdevelopmentplan")
    if not isinstance(plan, dict):
        plan = out["sb_individualdevelopmentplan"] = {}
        changed += 1
    start = config.AS_OF_DATE
    end = start + timedelta(days=config.HORIZON_DAYS)
    put(plan, "sb_startdate", start.isoformat())
    put(plan, "sb_enddate", end.isoformat())
    put(plan, "statuscode", 1)
    old_plan = (existing or {}).get("sb_individualdevelopmentplan") or {}
    if existing is not None and old_plan.get(PLAN_ID):
        put(plan, PLAN_ID, old_plan[PLAN_ID])
    elif not usable(plan.get(PLAN_ID)):
        put(plan, PLAN_ID, str(uuid.uuid4()))

    if contact is not None:
        ref = plan.get("sb_contactid")
        if not isinstance(ref, dict):
            ref = plan["sb_contactid"] = {"logicalname": "contact", "name": contact.get("fullname")}
            changed += 1
        put(ref, "id", contact["contactid"])

    existing_status = {i.get(ITEM_ID): i.get("statuscode")
                       for i in (existing or {}).get("items") or [] if isinstance(i, dict)}
    items = out.get("items")
    if not isinstance(items, list):
        items = out["items"] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        iid = item.get(ITEM_ID)
        if existing_status.get(iid) is not None and iid.lower() not in seen:
            put(item, "statuscode", existing_status[iid])
        else:
            if not usable(iid) or iid.lower() in seen:
                put(item, ITEM_ID, str(uuid.uuid4()))
            put(item, "statuscode", 1)
        seen.add(item[ITEM_ID].lower())
        if PLAN_ID in item:
            del item[PLAN_ID]
            changed += 1
        for key in ("sb_startdate", "sb_enddate"):
            val = item.get(key)
            if isinstance(val, str):
                try:
                    d = date.fromisoformat(val[:10])
                except ValueError:
                    continue
                put(item, key, min(max(d, start), end).isoformat())
    if _count is not None:
        _count.append(changed)
    return out


_PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}


def guard_learning(contact_id: str, learning: dict, gaps: list[dict],
                   base_ids: list[str] | None = None) -> tuple[dict, dict]:
    """Deterministic guardrail on the curator output: drop completed items, cap hours at the budget.

    Items are kept in gap priority order (high, medium, low; the first item of each gap goes first)
    while the hours of the kept set stay within the horizon budget. base_ids are references already in the
    plan (cert watch): their hours count against the budget. Returns (filtered learning, report).
    """
    base = [str(b).lower() for b in base_ids or []]
    learning = learning if isinstance(learning, dict) else {}
    gaps = [g for g in gaps or [] if isinstance(g, dict)]
    raw = learning.get("items") if isinstance(learning.get("items"), list) else []
    known = {k.lower() for k in known_ids()}
    dropped_unknown = [i.get("item_id") for i in raw
                       if isinstance(i, dict) and str(i.get("item_id")).lower() not in known]
    items = [i for i in raw if isinstance(i, dict) and str(i.get("item_id")).lower() in known]
    limit = budget.horizon_budget(contact_id)
    done = {h["template_id"].lower() for h in _history(resolve_contact(contact_id))
            if h["status"] == "Completed"}
    dropped_completed = [i.get("item_id") for i in items if str(i.get("item_id")).lower() in done]
    live = [i for i in items if str(i.get("item_id")).lower() not in done]

    rank: dict[str, int] = {}
    for g in gaps:
        for key in (g.get("skill"), g.get("skill_id")):
            if key:
                rank.setdefault(str(key).lower(), _PRIORITY_RANK.get(g.get("priority"), 2))
    seen_in_gap: dict[str, int] = {}
    keyed = []
    for n, i in enumerate(live):
        gap = str(i.get("gap_skill")).lower()
        pos = seen_in_gap[gap] = seen_in_gap.get(gap, -1) + 1
        keyed.append(((rank.get(gap, 2), pos, n), i))
    ordered = [i for _, i in sorted(keyed, key=lambda k: k[0])]
    kept_items: list[dict] = []
    kept_ids: list[str] = []
    base_hours = budget.plan_hours(base)
    # Pass 1: every high-priority gap keeps its shortest item, even over budget (coverage wins).
    for gap in dict.fromkeys(str(i.get("gap_skill")).lower() for i in ordered):
        if rank.get(gap, 2) != 0:
            continue
        options = [i for i in ordered if str(i.get("gap_skill")).lower() == gap]
        best = min(options, key=lambda i: budget.item_hours(i.get("item_id")))
        if str(best.get("item_id")).lower() in {str(k).lower() for k in kept_ids}:
            continue  # already kept for another high gap
        kept_items.append(best)
        kept_ids.append(best.get("item_id"))
    # Pass 2: fill the remaining budget in priority order.
    dropped_over: list[str] = []
    for i in ordered:
        if any(i is k for k in kept_items):
            continue
        iid = i.get("item_id")
        if str(iid).lower() in {str(k).lower() for k in kept_ids}:
            continue  # same item already kept for another gap: not a drop
        if budget.plan_hours(base + kept_ids + [iid]) <= limit:
            kept_items.append(i)
            kept_ids.append(iid)
        else:
            dropped_over.append(iid)
    kept_items.sort(key=lambda i: next(n for n, o in enumerate(ordered) if o is i))
    total = budget.plan_hours(base + kept_ids)
    out = {**learning, "items": kept_items}
    report = {"dropped_completed": dropped_completed, "dropped_unknown": dropped_unknown,
              "dropped_over_budget": dropped_over,
              "kept_hours": round(total - base_hours, 1), "budget_hours": max(0.0, round(limit - base_hours, 1)),
              "over_budget": total > limit}
    if base:
        report["existing_hours"] = base_hours
    return out, report


def _guard_attrs(report: dict) -> dict:
    return {"dropped_completed": len(report["dropped_completed"]),
            "dropped_unknown": len(report["dropped_unknown"]),
            "dropped_over_budget": len(report["dropped_over_budget"]),
            "kept_hours": report["kept_hours"], "budget_hours": report["budget_hours"],
            "over_budget": report["over_budget"]}


def make_stage(run: PdpRun, runner, client, cid: str):
    """The stage() helper shared by generate_pdp and cert_watch: span, error capture, error-key check."""
    def stage(name: str, input_text: str, **attrs) -> AgentRun | None:  # attrs become span attributes
        with stage_span(STAGE_SPANS[name], employee=cid, **attrs) as span:
            try:
                result = runner(client, name, input_text, _tools_for(name))
                message = stage_error(name, result.data) if result is not None else None
                if message:
                    run.errors[name] = message
                    result = None
            except StageError as exc:
                run.errors[name] = str(exc)
                result = None
            except Exception as exc:  # a stage must never take the whole run down
                run.errors[name] = f"Stage '{name}' failed: {type(exc).__name__}: {exc}"
                result = None
            if result is None:
                span.set_attribute("growthpath.error", run.errors[name])
            else:
                _set_stage_attrs(span, result)
            run.stages[name] = result
            return result

    return stage


def _validate(idp: dict, cid: str) -> list[str]:
    """validate_idp_draft that reports an unexpected draft shape as a validation error, not a traceback."""
    try:
        return validate_idp_draft(idp, cid)
    except Exception as exc:
        return [f"validation could not run: unexpected plan shape ({type(exc).__name__}: {exc})"]


def check_gap_data(run: PdpRun, name: str, data) -> list[dict] | None:
    """The gap list of the analyst output, or None (stage error recorded) when the shape is unexpected."""
    gaps = data.get("gaps") if isinstance(data, dict) else None
    gaps = [] if gaps is None else gaps
    if not isinstance(gaps, list) or not all(isinstance(g, dict) for g in gaps):
        run.errors[name] = f"Stage '{name}' failed: unexpected output shape (gaps must be a list of objects)"
        run.stages[name] = None
        return None
    return gaps


def missing_env_message() -> str | None:
    """A clear message when PROJECT_CONNECTION_STRING is not set, else None."""
    if config.settings().get("PROJECT_CONNECTION_STRING"):
        return None
    return ("PROJECT_CONNECTION_STRING is not set. Set it in growthpath/.env, "
            "or use --replay / Replay mode (no Azure).")


def budget_check(run: PdpRun, guard: dict) -> None:
    """Record run.errors['budget-check'] when the composed plan exceeds the horizon budget unflagged."""
    if run.idp is None or guard.get("over_budget"):
        return
    hours = budget.plan_hours(budget.idp_ref_ids(run.idp))
    limit = budget.horizon_budget(run.contact_id)
    if hours > limit:
        run.errors["budget-check"] = f"{hours} h planned, budget {limit} h"


def _openai_client():
    from azure.ai.projects import AIProjectClient
    from azure.identity import DefaultAzureCredential

    return AIProjectClient(endpoint=config.settings()["PROJECT_CONNECTION_STRING"],
                           credential=DefaultAzureCredential()).get_openai_client()


def generate_pdp(employee: str, target_job_profile_id: str | None = None, *,
                 runner=run_agent, parallel: bool = True, openai_client=None) -> PdpRun:
    contact = resolve_contact(employee)  # LookupError before any agent is called
    cid = contact["contactid"]
    run = PdpRun(contact_id=cid, target_job_profile_id=target_job_profile_id,
                 created_at=datetime.now(timezone.utc).isoformat())
    client = openai_client if openai_client is not None else _openai_client()

    stage = make_stage(run, runner, client, cid)

    with stage_span("generate", employee=cid, parallel=parallel) as root:
        run.trace_id = current_trace_id()
        base = [_block("EMPLOYEE_ID", cid),
                _block("TARGET_JOB_PROFILE_ID", target_job_profile_id or "none")]

        gap = stage(GAP, "\n".join(base))
        if gap is None:
            return run
        gaps = check_gap_data(run, GAP, gap.data)
        if gaps is None:
            return run
        root.set_attribute("growthpath.gap_count", len(gaps))
        with_gaps = "\n".join(base + [_block("GAPS_JSON", gap.data)])

        names = [CURATOR, MENTOR, GUARDIAN] if gaps else [GUARDIAN]
        for n in (CURATOR, MENTOR, GUARDIAN):
            run.stages.setdefault(n, None)
        if parallel and len(names) > 1:
            with ThreadPoolExecutor(max_workers=3) as pool:
                futures = [pool.submit(contextvars.copy_context().run, stage, n, with_gaps)
                           for n in names]
                for f in futures:
                    f.result()
        else:
            for n in names:
                stage(n, with_gaps)

        # The baseline template is always the CURRENT job profile (what the validator checks).
        profile_id = (contact.get("sb_jobprofileid") or {}).get("id")
        template = get_idp_template(profile_id) if profile_id else json.dumps(
            {"error": "no job profile for template"})
        learning, guard = guard_learning(
            cid, run.stages[CURATOR].data if run.stages.get(CURATOR) else {}, gaps)
        parts = base + [
            _block("GAPS_JSON", gap.data),
            _block("LEARNING_JSON", learning),
            _block("GUARDRAIL_JSON", guard),
            _block("MENTORS_JSON", run.stages[MENTOR].data if run.stages.get(MENTOR) else {}),
            _block("CERTIFICATIONS_JSON", run.stages[GUARDIAN].data if run.stages.get(GUARDIAN) else {}),
            _block("IDP_TEMPLATE_JSON", template),
            _block("AS_OF_DATE", config.AS_OF_DATE.isoformat()),
            "RULE: include every template item exactly once; do not add a template item twice.",
        ]
        if run.errors:
            parts.append(_block("STAGE_ERRORS", dict(run.errors)))
        composed = stage(COMPOSER, "\n".join(parts), **_guard_attrs(guard))
        if composed is None:
            return run

        counter: list[int] = []
        run.idp = normalize_idp(composed.data, contact=contact, _count=counter)
        root.set_attribute("growthpath.normalized_fields", counter[0])
        run.markdown = _markdown(composed.text)
        run.validation_errors = _validate(run.idp, cid)
        budget_check(run, guard)
        root.set_attribute("growthpath.item_count", len(run.idp.get("items") or []))
        root.set_attribute("growthpath.validation_error_count", len(run.validation_errors))
    return run


def _sources(run: PdpRun) -> list[str]:
    """Unique curator citations as 'filename (template <id from file name>)'."""
    curator = run.stages.get(CURATOR)
    seen: list[str] = []
    for c in (curator.citations if curator else []):
        name = c.get("filename")
        if name:
            label = f"{name} (template {name.rsplit('.', 1)[0]})"
            if label not in seen:
                seen.append(label)
    return seen


def _print_run(run: PdpRun) -> None:
    if run.markdown:
        print(run.markdown)
    sources = _sources(run)
    if sources:
        print("\nSources:")
        for s in sources:
            print(f"- {s}")
    for name, err in run.errors.items():
        print(f"ERROR {name}: {err}")
    if run.idp is None:
        print("Validation: not run (no plan produced)")
    elif run.validation_errors:
        print("Validation: FAILED")
        for e in run.validation_errors:
            print(f"- {e}")
    else:
        print("Validation: OK")
    print(f"Trace ID: {run.trace_id}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m growthpath.orchestrator")
    ap.add_argument("--employee", required=True)
    ap.add_argument("--target")
    ap.add_argument("--sequential", action="store_true")
    ap.add_argument("--replay", action="store_true", help="show the saved run, no Azure calls")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):  # Windows consoles (cp1251) cannot print U+202F etc.
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    from growthpath import store  # late import: store imports PdpRun from this module
    try:
        contact = resolve_contact(args.employee)
    except LookupError as exc:
        print(exc)
        return 2
    if args.replay:
        try:
            run = store.load_run(contact["contactid"])
        except (FileNotFoundError, ValueError) as exc:
            print(exc)
            return 2
    else:
        problem = missing_env_message()
        if problem:
            print(f"ERROR: {problem}")
            return 2
        try:
            setup_tracing()
            run = generate_pdp(args.employee, args.target, parallel=not args.sequential)
        except Exception as exc:
            print(f"ERROR: {type(exc).__name__}: {exc}")
            return 1
        path = store.save_run(run)
        if run.idp is None:
            print(f"Failed run saved to {path}. The last good run is unchanged.")
    _print_run(run)
    return 0 if run.idp is not None else 1


if __name__ == "__main__":
    sys.exit(main())
