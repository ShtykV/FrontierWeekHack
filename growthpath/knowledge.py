"""Vector store with the internal learning library (Foundry file search)."""

import json
import time

import openai

from growthpath.config import LIBRARY_DIR, STATE_FILE, settings

VECTOR_STORE_NAME = "contoso-learning-library"


def _read_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _upload_file(openai_client, path, attempts: int = 4) -> str:
    """Upload one file by basename. Data-asset registration fails intermittently with 400, so retry."""
    for attempt in range(1, attempts + 1):
        try:
            return openai_client.files.create(
                file=(path.name, path.read_bytes()), purpose="assistants"
            ).id
        except openai.BadRequestError:
            if attempt == attempts:
                raise
            time.sleep(attempt)


def ensure_vector_store(openai_client, rebuild: bool = False) -> str:
    """Return the id of the library vector store, creating and filling it when needed."""
    state = _read_state()
    stored = state.get("vector_store_id")
    if stored and not rebuild:
        try:
            openai_client.vector_stores.retrieve(stored)
            return stored
        except openai.NotFoundError:  # store was deleted: create a new one
            pass
    store = openai_client.vector_stores.create(name=VECTOR_STORE_NAME)
    paths = sorted(LIBRARY_DIR.glob("*.md"))
    try:
        # Sequential uploads by basename: the parallel batch upload is rejected by data-asset registration.
        file_ids = [_upload_file(openai_client, p) for p in paths]
        batch = openai_client.vector_stores.file_batches.create_and_poll(
            vector_store_id=store.id, file_ids=file_ids
        )
    except BaseException:
        openai_client.vector_stores.delete(store.id)
        raise
    completed = batch.file_counts.completed
    if completed != len(paths):
        openai_client.vector_stores.delete(store.id)
        raise RuntimeError(
            f"vector store upload incomplete: {completed}/{len(paths)} files completed "
            f"(failed={batch.file_counts.failed})"
        )
    state["vector_store_id"] = store.id
    _write_state(state)
    return store.id


def main() -> None:
    from azure.ai.projects import AIProjectClient
    from azure.identity import DefaultAzureCredential

    client = AIProjectClient(
        endpoint=settings()["PROJECT_CONNECTION_STRING"], credential=DefaultAzureCredential()
    )
    openai_client = client.get_openai_client()
    vs_id = ensure_vector_store(openai_client)
    vs = openai_client.vector_stores.retrieve(vs_id)
    print(f"vector_store_id={vs_id} files={vs.file_counts.completed}/{vs.file_counts.total}")


if __name__ == "__main__":
    main()
