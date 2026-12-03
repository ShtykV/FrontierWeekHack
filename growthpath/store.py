"""Run persistence: save live PdpRuns to output/ and load them back for replay."""

import json
import os
from dataclasses import asdict, fields
from pathlib import Path

from growthpath import config
from growthpath.orchestrator import PdpRun
from growthpath.runtime import AgentRun
from growthpath.tools import resolve_contact


def _write(path: Path, text: str) -> None:
    """Atomic write: temp file in the same folder, then os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def save_run(run: PdpRun) -> Path:
    """Save a run. A run with a plan writes output/runs/<id>.json and output/pdp/<id>.json + .md.

    A failed run (no idp) goes to output/runs/<id>.failed.json only: the last good run and the plan
    stay untouched, so Replay keeps working after a failed live attempt.
    """
    out = Path(config.OUTPUT_DIR)
    text = json.dumps(asdict(run), ensure_ascii=False, indent=2)
    if run.idp is None:
        path = out / "runs" / f"{run.contact_id}.failed.json"
        _write(path, text)
        return path
    path = out / "runs" / f"{run.contact_id}.json"
    _write(out / "pdp" / f"{run.contact_id}.json", json.dumps(run.idp, ensure_ascii=False, indent=2))
    _write(out / "pdp" / f"{run.contact_id}.md", run.markdown)
    _write(path, text)
    (out / "runs" / f"{run.contact_id}.failed.json").unlink(missing_ok=True)
    return path


def _slug(contact_id: str) -> str:
    try:
        return resolve_contact(contact_id)["x_slug"]
    except Exception:
        return contact_id


def _build(cls, data: dict):
    names = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in data.items() if k in names})


def load_run(contact_id: str) -> PdpRun:
    path = Path(config.OUTPUT_DIR) / "runs" / f"{contact_id}.json"
    cmd = f"python -m growthpath.orchestrator --employee {_slug(contact_id)}"
    if not path.exists():
        raise FileNotFoundError(f"No saved run for {contact_id}. run live first: {cmd}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        data["stages"] = {k: (_build(AgentRun, v) if v is not None else None)
                          for k, v in (data.get("stages") or {}).items()}
        return _build(PdpRun, data)
    except (ValueError, TypeError, AttributeError, KeyError) as exc:
        raise ValueError(f"saved run is unreadable ({type(exc).__name__}) "
                         f"- run live again: {cmd}") from exc


def load_idp(contact_id: str) -> dict | None:
    path = Path(config.OUTPUT_DIR) / "pdp" / f"{contact_id}.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None  # corrupt plan file: the caller warns and starts a fresh plan
    return data if isinstance(data, dict) else None
