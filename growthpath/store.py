"""Run persistence: save live PdpRuns to output/ and load them back for replay."""

import json
from dataclasses import asdict, fields
from pathlib import Path

from growthpath import config
from growthpath.orchestrator import PdpRun
from growthpath.runtime import AgentRun
from growthpath.tools import resolve_contact


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def save_run(run: PdpRun) -> Path:
    """Write output/runs/<id>.json (always) and output/pdp/<id>.json + .md (when idp exists)."""
    out = Path(config.OUTPUT_DIR)
    path = out / "runs" / f"{run.contact_id}.json"
    _write(path, json.dumps(asdict(run), ensure_ascii=False, indent=2))
    if run.idp is not None:
        _write(out / "pdp" / f"{run.contact_id}.json",
               json.dumps(run.idp, ensure_ascii=False, indent=2))
        _write(out / "pdp" / f"{run.contact_id}.md", run.markdown)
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
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
