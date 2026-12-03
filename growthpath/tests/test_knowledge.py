from types import SimpleNamespace as NS

import httpx
import openai
import pytest

from growthpath import knowledge


def _err(cls, code):
    req = httpx.Request("GET", "http://x")
    return cls("boom", response=httpx.Response(code, request=req), body=None)


class FakeStores:
    def __init__(self, retrieve_exc=None, completed=None):
        self.retrieve_exc, self.completed = retrieve_exc, completed
        self.created, self.deleted = 0, []
        self.file_batches = NS(upload_and_poll=self._upload)

    def retrieve(self, vid):
        if self.retrieve_exc:
            raise self.retrieve_exc
        return NS(id=vid)

    def create(self, name):
        self.created += 1
        return NS(id="vs_new")

    def delete(self, vid):
        self.deleted.append(vid)

    def _upload(self, vector_store_id, files):
        n = len(files) if self.completed is None else self.completed
        return NS(file_counts=NS(completed=n, failed=len(files) - n))


@pytest.fixture
def state(tmp_path, monkeypatch):
    f = tmp_path / "state.json"
    monkeypatch.setattr(knowledge, "STATE_FILE", f)
    return f


def _client(stores):
    return NS(vector_stores=stores)


def test_reuses_valid_id(state):
    state.write_text('{"vector_store_id": "vs_old"}')
    stores = FakeStores()
    assert knowledge.ensure_vector_store(_client(stores)) == "vs_old"
    assert stores.created == 0


def test_404_creates_new_store(state):
    state.write_text('{"vector_store_id": "vs_old"}')
    stores = FakeStores(retrieve_exc=_err(openai.NotFoundError, 404))
    assert knowledge.ensure_vector_store(_client(stores)) == "vs_new"
    assert '"vs_new"' in state.read_text()


def test_500_is_reraised_without_new_store(state):
    state.write_text('{"vector_store_id": "vs_old"}')
    stores = FakeStores(retrieve_exc=_err(openai.InternalServerError, 500))
    with pytest.raises(openai.InternalServerError):
        knowledge.ensure_vector_store(_client(stores))
    assert stores.created == 0
    assert '"vs_old"' in state.read_text()


def test_incomplete_upload_deletes_store_and_keeps_state(state):
    stores = FakeStores(completed=3)
    with pytest.raises(RuntimeError):
        knowledge.ensure_vector_store(_client(stores))
    assert stores.deleted == ["vs_new"]
    assert not state.exists()
