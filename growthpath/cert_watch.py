"""Proactive flow: certificates that expire within the window (or already expired) update the IDP."""

import json
import sys
from pathlib import Path
from datetime import date, datetime, timezone

from growthpath import config
from growthpath.orchestrator import (COMPOSER, CURATOR, GUARDIAN, PdpRun, _block,
                                     _markdown, _openai_client, _validate,
                                     generate_pdp, guard_learning, normalize_idp, _guard_attrs,
                                     budget_check, make_stage, missing_env_message)
from growthpath import budget
from growthpath.runtime import run_agent
from growthpath.tools import _load, get_employee_certificates, get_idp_template, resolve_contact
from growthpath.tracing import current_trace_id, setup_tracing, stage_span


ITEM_ID = "sb_individualdevelopmentplanitemid"


def scan(as_of: date = config.AS_OF_DATE) -> list[dict]:
    """Expiring (0..window days) or expired certificates of every employee."""
    rows = []
    for c in _load("contact"):
        certs = json.loads(get_employee_certificates(c["x_slug"])).get("certificates", [])
        for cert in certs:
            if not cert.get("expires"):
                continue
            days = (date.fromisoformat(cert["expires"]) - as_of).days
            if days <= config.EXPIRY_WINDOW_DAYS:
                rows.append({"contact_id": c["contactid"], "slug": c["x_slug"],
                             "cert_id": cert["certificate_id"], "name": cert["name"],
                             "issuer": cert.get("issuer"), "expires_on": cert["expires"],
                             "status": "expired" if days < 0 else "expiring", "days_left": days})
    return rows


def _update(cid: str, existing: dict, rows: list[dict], runner, client) -> PdpRun:
    contact = resolve_contact(cid)
    run = PdpRun(contact_id=cid, target_job_profile_id=None,
                 created_at=datetime.now(timezone.utc).isoformat())

    stage = make_stage(run, runner, client, cid)

    with stage_span("cert_watch", employee=cid, certificates=len(rows)) as root:
        run.trace_id = current_trace_id()
        # Requirements profile for the guardian: the target profile when set, else the current one (GUIDs).
        requirements = ((contact.get("x_targetjobprofileid") or {}).get("id")
                        or (contact.get("sb_jobprofileid") or {}).get("id") or "none")
        base = [_block("EMPLOYEE_ID", cid), _block("TARGET_JOB_PROFILE_ID", requirements)]
        guardian = stage(GUARDIAN, "\n".join(base))
        renewal = [{"name": r.get("name") or r["cert_id"], "issuer": r.get("issuer"),
                    "expires_on": r.get("expires_on"), "status": r["status"]} for r in rows]
        curator = stage(CURATOR, "\n".join(base + [_block("RENEWAL_JSON", renewal)]))
        profile_id = (contact.get("sb_jobprofileid") or {}).get("id")
        template = get_idp_template(profile_id) if profile_id else json.dumps(
            {"error": "no job profile for template"})
        # Renewal items behave like high-priority gaps; hours already in the IDP use up the budget.
        gaps = [{"skill": r["name"], "priority": "high"} for r in renewal]
        learning, guard = guard_learning(cid, curator.data if curator else {}, gaps,
                                         base_ids=budget.idp_ref_ids(existing))
        parts = base + [
            "MODE: UPDATE",
            _block("EXISTING_IDP", existing),
            _block("CERTIFICATIONS_JSON", guardian.data if guardian else {}),
            _block("LEARNING_JSON", learning),
            _block("GUARDRAIL_JSON", guard),
            _block("IDP_TEMPLATE_JSON", template),
            _block("AS_OF_DATE", config.AS_OF_DATE.isoformat()),
            "RULE: keep every existing item unchanged; add or update only certification-renewal items.",
        ]
        if run.errors:
            parts.append(_block("STAGE_ERRORS", dict(run.errors)))
        composed = stage(COMPOSER, "\n".join(parts), **_guard_attrs(guard))
        if composed is not None:
            run.idp = normalize_idp(composed.data, existing=existing, contact=contact)
            have = {i.get(ITEM_ID) for i in run.idp.get("items") or [] if isinstance(i, dict)}
            lost = [i for i in existing.get("items") or [] if i.get(ITEM_ID) not in have]
            if lost:  # code-level guarantee: existing items always survive an update
                run.idp.setdefault("items", []).extend(lost)
                run.errors["cert-watch-merge"] = (
                    f"Composer dropped {len(lost)} existing item(s); re-inserted unchanged.")
            budget_check(run, guard)
            root.set_attribute("growthpath.merged_items", len(lost))
            run.markdown = _markdown(composed.text)
            run.validation_errors = _validate(run.idp, cid)
            root.set_attribute("growthpath.validation_error_count", len(run.validation_errors))
    return run


def watch(runner=run_agent, openai_client=None) -> list[PdpRun]:
    from growthpath import store  # late import: store imports PdpRun from orchestrator
    rows = scan()
    client = openai_client if openai_client is not None else (_openai_client() if rows else None)
    runs = []
    for cid in dict.fromkeys(r["contact_id"] for r in rows):
        existing = store.load_idp(cid)
        if existing is None and (Path(config.OUTPUT_DIR) / "pdp" / f"{cid}.json").exists():
            print(f"WARNING: saved plan for {cid} is unreadable; generating a new plan.", file=sys.stderr)
        if existing is None:
            run = generate_pdp(cid, runner=runner, openai_client=client)
        else:
            run = _update(cid, existing, [r for r in rows if r["contact_id"] == cid], runner, client)
        store.save_run(run)
        runs.append(run)
    return runs


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    problem = missing_env_message()
    if problem:
        print(f"ERROR: {problem}")
        return 2
    setup_tracing()
    rows = scan()
    print(f"Certificate scan as of {config.AS_OF_DATE} (window {config.EXPIRY_WINDOW_DAYS} days)")
    for r in rows:
        print(f"- {r['slug']:<14} {r['name']:<28} {r['status']:<9} days_left={r['days_left']}")
    try:
        runs = watch()
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}")
        return 1
    for run in runs:
        slug = resolve_contact(run.contact_id)["x_slug"]
        if run.idp is None:
            state = "no plan produced"
        else:
            state = "FAILED: " + "; ".join(run.validation_errors) if run.validation_errors else "OK"
        print(f"{slug}: validation {state} | trace {run.trace_id}")
        for n, e in run.errors.items():
            print(f"  ERROR {n}: {e}")
    return 0 if all(r.idp is not None for r in runs) else 1


if __name__ == "__main__":
    sys.exit(main())
