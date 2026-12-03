"""Evaluate GrowthPath PDP runs: custom code evaluators + Azure AI Evaluation built-ins.

    python -m growthpath.evaluation.run_eval [--replay] [--cases id,id | --limit N]

Live mode runs the five-agent pipeline per dataset row and saves each run to
output/eval/runs/<case_id>.json (never to output/runs, which holds the demo runs); --replay reads those
runs (or --runs-dir) without agent calls. A saved run for a different target profile is reported as stale. Results go to output/eval/results.json and output/eval/summary.md and,
when possible, to the Foundry project so they show in the portal.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

from growthpath import config
from growthpath.evaluation.custom_evaluators import CUSTOM_EVALUATORS, load_dataset

CURATOR, GAP, COMPOSER = "learning-curator", "skills-gap-analyst", "pdp-composer"
CUSTOM_METRICS = ["no_invented_ids", "gap_coverage", "cert_coverage", "within_time_budget",
                  "no_completed_recommended", "error_handled"]
BUILTIN_METRICS = ["groundedness", "relevance", "coherence", "task_adherence", "tool_call_accuracy"]
BINARY = {"no_invented_ids", "within_time_budget", "no_completed_recommended", "error_handled"}


# ---------------------------------------------------------------- runs
def default_runs_dir() -> Path:
    return Path(config.OUTPUT_DIR) / "eval" / "runs"


def _target(value) -> str | None:
    return str(value) if value else None


def run_case(case: dict, *, replay: bool, runs_dir: Path | None = None) -> dict:
    """Return the PdpRun for a case as a dict, or {"idp": None, "error": ...} when it failed.

    Runs live in <runs_dir>/<case_id>.json (default output/eval/runs). Live mode writes there; replay
    reads from there. A saved run whose target profile differs from the case is a stale run:
    it comes back as an error row with "stale": True and is never scored as a pass."""
    from growthpath.tools import resolve_contact

    runs_dir = Path(runs_dir) if runs_dir is not None else default_runs_dir()
    path = runs_dir / f"{case['case_id']}.json"
    try:
        contact_id = resolve_contact(case["employee"])["contactid"]  # no agent call for unknown employees
        if replay:
            if not path.exists():
                raise FileNotFoundError(f"No saved run for case {case['case_id']} in {runs_dir}. Run live first.")
            out = json.loads(path.read_text(encoding="utf-8"))
            want, got = _target(case.get("target_job_profile")), _target(out.get("target_job_profile_id"))
            if want != got:
                return {"idp": None, "stale": True,
                        "error": f"stale run: saved target {got!r} differs from case target {want!r}"}
            out["error"] = None
            return out
        from growthpath.orchestrator import generate_pdp
        run = generate_pdp(case["employee"], case.get("target_job_profile"))
        out = dataclasses.asdict(run)
        try:
            runs_dir.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, path)
        except Exception as exc:  # saving is a convenience for --replay
            print(f"  (could not save run: {exc})", file=sys.stderr)
        out["error"] = None
        return out
    except (LookupError, FileNotFoundError) as exc:
        return {"idp": None, "error": str(exc)}
    except Exception as exc:
        return {"idp": None, "error": f"{type(exc).__name__}: {exc}"}


def _stage(run: dict, name: str) -> dict:
    return (run.get("stages") or {}).get(name) or {}


def _tool_calls(*stages: dict) -> list[dict]:
    calls = []
    for st in stages:
        for n, c in enumerate(st.get("tool_calls") or []):
            args = c.get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    args = {}
            calls.append({"type": "tool_call", "tool_call_id": f"{st.get('agent', 'agent')}-{n}",
                          "name": c.get("name"), "arguments": args or {}})
    return calls


def _tool_definitions(calls: list[dict]) -> list[dict]:
    from growthpath.tools import TOOL_DESCRIPTIONS, TOOL_SCHEMAS
    schemas = {**TOOL_SCHEMAS, "file_search": {  # agent-side tool over the contoso-learning-library vector store
        "type": "object", "properties": {"queries": {"type": "array", "items": {"type": "string"}}},
        "required": ["queries"]}}
    descriptions = {**TOOL_DESCRIPTIONS, "file_search": "Search the Contoso learning library (vector store) for course material."}
    return [{"name": n, "description": descriptions.get(n, n), "parameters": schemas[n]}
            for n in dict.fromkeys(c["name"] for c in calls) if n in schemas]


def build_row(case: dict, run: dict) -> dict:
    """One evaluation row: inputs for the built-in evaluators plus run and case for the custom ones."""
    target = case.get("target_job_profile")
    query = (f"Draft a 90-day Individual Development Plan for {case['employee']}"
             + (f" with the target job profile {target}." if target else "."))
    curator, gap = _stage(run, CURATOR), _stage(run, GAP)
    quotes = [c.get("quote", "") for c in curator.get("citations") or [] if c.get("quote")]
    tool_out = [str(c.get("output", "")) for c in curator.get("tool_calls") or []]
    calls = _tool_calls(gap, curator)
    return {
        "case_id": case["case_id"], "query": query,
        "response": run.get("markdown") or "",
        "curator_response": curator.get("text") or "",
        "curator_context": "\n\n".join(quotes + tool_out),
        "query_messages": [{"role": "user", "content": [{"type": "text", "text": query}]}],
        "response_messages": [{"role": "assistant", "content": [
            {"type": "text", "text": run.get("markdown") or "(no plan: " + str(run.get("error")) + ")"}]}],
        "tool_calls": calls, "tool_definitions": _tool_definitions(calls),
        "run": run, "case": case,
    }


# ---------------------------------------------------------------- judge model
def judge_config(settings: dict) -> dict:
    """Entra-auth config for the judge. The Foundry project endpoint host maps to the OpenAI endpoint."""
    host = urlparse(settings["PROJECT_CONNECTION_STRING"]).netloc
    account = host.split(".")[0]
    return {"azure_endpoint": f"https://{account}.openai.azure.com",
            "azure_deployment": settings["MODEL_DEPLOYMENT_NAME"], "api_version": "2024-12-01-preview"}


def build_evaluators(settings: dict) -> tuple[dict, dict]:
    from azure.ai.evaluation import (CoherenceEvaluator, GroundednessEvaluator, RelevanceEvaluator,
                                     TaskAdherenceEvaluator, ToolCallAccuracyEvaluator)
    from azure.identity import DefaultAzureCredential

    cfg, cred = judge_config(settings), DefaultAzureCredential()
    evaluators = {n: cls() for n, cls in CUSTOM_EVALUATORS.items()}
    evaluators |= {
        "groundedness": GroundednessEvaluator(cfg, credential=cred),
        "relevance": RelevanceEvaluator(cfg, credential=cred),
        "coherence": CoherenceEvaluator(cfg, credential=cred),
        "task_adherence": TaskAdherenceEvaluator(cfg, credential=cred),
        "tool_call_accuracy": ToolCallAccuracyEvaluator(cfg, credential=cred),
    }
    run_case_map = {"column_mapping": {"run": "${data.run}", "case": "${data.case}"}}
    mapping = {n: run_case_map for n in CUSTOM_EVALUATORS}
    d = "${data.%s}"
    mapping |= {
        "groundedness": {"column_mapping": {"query": d % "query", "response": d % "curator_response",
                                            "context": d % "curator_context"}},
        "relevance": {"column_mapping": {"query": d % "query", "response": d % "response"}},
        "coherence": {"column_mapping": {"query": d % "query", "response": d % "response"}},
        "task_adherence": {"column_mapping": {"query": d % "query_messages",
                                              "response": d % "response_messages"}},
        "tool_call_accuracy": {"column_mapping": {"query": d % "query", "tool_calls": d % "tool_calls",
                                                  "tool_definitions": d % "tool_definitions"}},
    }
    return evaluators, mapping


# ---------------------------------------------------------------- results
def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or (isinstance(v, float) and math.isnan(v)):
        return None
    return float(v)


def collect(rows: list[dict]) -> dict[str, dict]:
    """case_id -> {metric: value, ...} from evaluate() rows ('outputs.<evaluator>.<key>' columns)."""
    out: dict[str, dict] = {}
    for row in rows:
        cid = row.get("inputs.case_id") or row.get("case_id")
        res = out.setdefault(cid, {})
        for k, v in row.items():
            if k.startswith("outputs."):
                parts = k.split(".", 2)
                res[parts[2] if len(parts) == 3 else parts[1]] = v
    return out


def means(per_case: dict[str, dict]) -> dict[str, float | None]:
    result = {}
    for m in CUSTOM_METRICS + BUILTIN_METRICS:
        vals = [n for r in per_case.values() if (n := _num(r.get(m))) is not None]
        result[m] = round(sum(vals) / len(vals), 3) if vals else None
    return result


def failures(per_case: dict[str, dict]) -> dict[str, list[str]]:
    bad: dict[str, list[str]] = {}
    for cid, r in per_case.items():
        why = []
        for m in CUSTOM_METRICS:
            v = _num(r.get(m))
            if v is None:
                continue
            if v < 1:
                extra = {"no_invented_ids": "unknown_ids", "gap_coverage": "missing_gap_skills",
                         "cert_coverage": "missing_cert_actions", "no_completed_recommended": "recommended"}.get(m)
                detail = f" {r.get(extra)}" if extra and r.get(extra) else ""
                why.append(f"{m}={v:g}{detail}")
        for m in BUILTIN_METRICS:
            if str(r.get(f"{m}_result", "")).lower() == "fail":
                why.append(f"{m}={r.get(m)} (below threshold)")
        if why:
            bad[cid] = why
    return bad


def write_summary(path, mean: dict, bad: dict, n_cases: int, notes: list[str]) -> None:
    lines = ["# GrowthPath evaluation summary", "", f"Cases: {n_cases}", "",
             "| Metric | Mean |", "|---|---|"]
    for m, v in mean.items():
        lines.append(f"| {m} | {'n/a' if v is None else v} |")
    lines += ["", "## Cases below target", ""]
    lines += [f"- `{cid}`: " + "; ".join(why) for cid, why in bad.items()] or ["None."]
    if notes:
        lines += ["", "## Notes", ""] + [f"- {n}" for n in notes]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def select(cases: list[dict], names: str | None, limit: int | None) -> list[dict]:
    if names:
        wanted = [n.strip() for n in names.split(",") if n.strip()]
        unknown = [n for n in wanted if n not in {c["case_id"] for c in cases}]
        if unknown:
            raise SystemExit(f"unknown case ids: {unknown}")
        return [c for c in cases if c["case_id"] in wanted]
    return cases[:limit] if limit else cases


def _evaluate_all(args, data_path, out_dir, notes: list[str]) -> dict:
    """Custom evaluators plus the Azure AI Evaluation built-ins (judge model), optionally logged to Foundry."""
    from azure.ai.evaluation import evaluate
    settings = config.settings()
    evaluators, mapping = build_evaluators(settings)
    kwargs = dict(data=str(data_path), evaluators=evaluators, evaluator_config=mapping,
                  evaluation_name="growthpath-pdp-eval")
    project = settings["PROJECT_CONNECTION_STRING"]
    result = None
    if not args.no_foundry:
        try:
            result = evaluate(**kwargs, azure_ai_project=project, output_path=str(out_dir / "evaluate_raw.json"))
        except Exception as exc:
            notes.append(f"Logging to Foundry failed ({type(exc).__name__}: {str(exc)[:300]}); results are local only.")
            print(notes[-1], file=sys.stderr)
    if result is None:
        result = evaluate(**kwargs, output_path=str(out_dir / "evaluate_raw.json"))
    if result.get("studio_url"):
        notes.append(f"Foundry portal: {result['studio_url']}")
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m growthpath.evaluation.run_eval")
    ap.add_argument("--replay", action="store_true", help="use saved runs instead of running live")
    ap.add_argument("--cases", help="comma-separated case_ids to run")
    ap.add_argument("--limit", type=int, help="run only the first N dataset rows")
    ap.add_argument("--runs-dir", type=Path, help="read/write runs in this folder (default: output/eval/runs)")
    ap.add_argument("--custom-only", action="store_true",
                    help="run only the code evaluators (no Azure, no judge model)")
    ap.add_argument("--fail-below", action="append", default=[], metavar="METRIC=MIN",
                    help="exit 1 when the mean of METRIC is below MIN (repeatable)")
    ap.add_argument("--no-foundry", action="store_true", help="do not send results to the Foundry project")
    args = ap.parse_args(argv)
    if args.runs_dir and not args.replay:
        ap.error("--runs-dir needs --replay")
    gates = {}
    for spec in args.fail_below:
        name, _, minimum = spec.partition("=")
        if name not in CUSTOM_METRICS + BUILTIN_METRICS or not minimum:
            ap.error(f"bad --fail-below {spec!r}; use METRIC=MIN with a known metric")
        gates[name] = float(minimum)

    cases = select(load_dataset(), args.cases, args.limit)
    out_dir = config.OUTPUT_DIR / "eval"
    out_dir.mkdir(parents=True, exist_ok=True)
    if not args.replay and not args.custom_only:
        from growthpath.tracing import setup_tracing
        setup_tracing()  # live eval runs carry a trace id like the demo runs
    rows, stale = [], []
    for case in cases:
        print(f"[{case['case_id']}] {'replay' if args.replay else 'live'} ...", flush=True)
        run = run_case(case, replay=args.replay, runs_dir=args.runs_dir)
        if run.get("stale"):
            stale.append(case["case_id"])
            print(f"  STALE: {run['error']}", file=sys.stderr)
        rows.append(build_row(case, run))
    data_path = out_dir / "eval_input.jsonl"
    data_path.write_text("\n".join(json.dumps(r, ensure_ascii=False, default=str) for r in rows) + "\n",
                         encoding="utf-8")

    notes: list[str] = []
    if stale:
        notes.append(f"Stale runs (target differs from the case, scored as failed): {', '.join(stale)}")
    if args.custom_only:
        custom = {n: cls() for n, cls in CUSTOM_EVALUATORS.items()}
        result = {"rows": [{"inputs.case_id": r["case_id"],
                            **{f"outputs.{n}.{k}": v for n, ev in custom.items()
                               for k, v in ev(run=r["run"], case=r["case"]).items()}} for r in rows]}
        notes.append("Custom evaluators only (no judge model).")
    else:
        result = _evaluate_all(args, data_path, out_dir, notes)

    per_case = collect(result.get("rows") or [])
    mean, bad = means(per_case), failures(per_case)
    (out_dir / "results.json").write_text(json.dumps(
        {"mode": "replay" if args.replay else "live", "cases": [c["case_id"] for c in cases], "means": mean,
         "failed_cases": bad, "stale_cases": stale, "per_case": per_case, "metrics": result.get("metrics"),
         "studio_url": result.get("studio_url"), "notes": notes}, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8")
    write_summary(out_dir / "summary.md", mean, bad, len(cases), notes)
    print((out_dir / "summary.md").read_text(encoding="utf-8"))
    low = {m: (mean.get(m), minimum) for m, minimum in gates.items()
           if mean.get(m) is None or mean[m] < minimum}
    for m, (got, minimum) in low.items():
        print(f"GATE FAILED: {m} mean {got} is below {minimum}", file=sys.stderr)
    return 1 if low else 0


if __name__ == "__main__":
    raise SystemExit(main())
