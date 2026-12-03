"""Deterministic Dataverse-style IDs for mock records."""

import re
import uuid

NAMESPACE = uuid.UUID("6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f")

GUID_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE
)


def make_id(table: str, slug: str) -> str:
    """Return a stable GUID for a record of `table` identified by `slug`."""
    return str(uuid.uuid5(NAMESPACE, f"{table}:{slug}"))


def lookup(table: str, slug: str, name: str) -> dict:
    """Return a Dataverse-style lookup value."""
    return {"id": make_id(table, slug), "logicalname": table, "name": name}
