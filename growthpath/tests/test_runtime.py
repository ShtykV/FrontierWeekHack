import json
from types import SimpleNamespace as NS

import pytest

from growthpath.runtime import AgentRun, StageError, extract_json, run_agent


def test_extract_json_fenced():
    text = 'intro\n```json\n{"a": 1}\n```\nmid\n```json\n{"a": 2}\n```\nbye'
    assert extract_json(text) == {"a": 2}


def test_extract_json_plain():
    assert extract_json('  {"a": [1, 2]} ') == {"a": [1, 2]}


@pytest.mark.parametrize("text", ["not json", "", "[1, 2]", "```json\n{bad\n```"])
def test_extract_json_invalid_raises(text):
    with pytest.raises(ValueError):
        extract_json(text)


def msg_item(text, annotations=()):
    part = NS(type="output_text", text=text, annotations=list(annotations))
    return NS(type="message", content=[part])


def resp(output, text="", tokens=10):
    return NS(output=output, output_text=text, usage=NS(total_tokens=tokens))


class FakeClient:
    def __init__(self, responses_queue):
        self.queue = list(responses_queue)
        self.calls = []
        self.deleted = []
        self.conversations = NS(
            create=lambda: NS(id="conv1"),
            delete=lambda conversation_id: self.deleted.append(conversation_id),
        )
        self.responses = NS(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return self.queue.pop(0)


def test_run_agent_executes_tool_calls():
    call = NS(type="function_call", name="echo", arguments='{"x": "hi"}', call_id="c1")
    cite = NS(type="file_citation", file_id="f1", filename="a.md", quote="q")
    client = FakeClient([
        resp([call], tokens=5),
        resp([msg_item('```json\n{"ok": true}\n```', [cite])], '```json\n{"ok": true}\n```', tokens=7),
    ])
    run = run_agent(client, "x", "go", {"echo": lambda x: f"echo:{x}"})
    assert isinstance(run, AgentRun)
    assert run.data == {"ok": True}
    assert run.tool_calls[0]["name"] == "echo"
    assert run.tool_calls[0]["arguments"] == {"x": "hi"}
    assert run.tool_calls[0]["output"] == "echo:hi"
    assert run.citations == [{"file_id": "f1", "filename": "a.md", "quote": "q"}]
    assert run.tokens == 12
    assert run.json_retry is False
    assert run.latency_ms >= 0
    assert client.calls[0]["extra_body"] == {"agent_reference": {"name": "x", "type": "agent_reference"}}
    assert client.calls[1]["input"][0]["call_id"] == "c1"
    assert client.deleted == ["conv1"]


def test_run_agent_unknown_tool_returns_error_output():
    call = NS(type="function_call", name="nope", arguments="{}", call_id="c1")
    client = FakeClient([resp([call]), resp([], '{"ok": 1}')])
    run = run_agent(client, "x", "go", {})
    assert "Unknown tool" in run.tool_calls[0]["output"]
    assert json.loads(run.tool_calls[0]["output"])["error"]


def test_run_agent_retries_once_then_succeeds():
    client = FakeClient([resp([], "garbage"), resp([], '{"a": 1}')])
    run = run_agent(client, "x", "go", {})
    assert run.json_retry is True
    assert run.data == {"a": 1}


def test_run_agent_retries_once_then_raises():
    client = FakeClient([resp([], "bad"), resp([], "still bad")])
    with pytest.raises(StageError) as exc:
        run_agent(client, "x", "go", {})
    assert exc.value.stage == "x"
    assert len(client.calls) == 2
    assert client.deleted == ["conv1"]


def fs_item(results, queries=("q1",)):
    return NS(type="file_search_call", queries=list(queries), results=results)


def test_file_search_call_recorded_and_cited():
    res = [
        NS(file_id="f1", filename="a.md", score=0.9, text="x" * 500),
        NS(file_id="f1", filename="a.md", score=0.8, text="dup"),
        NS(file_id="f2", filename="b.md", score=0.5, text="bbb"),
    ]
    client = FakeClient([resp([fs_item(res)], '{"a": 1}')])
    run = run_agent(client, "x", "go", {})
    fs = [c for c in run.tool_calls if c["name"] == "file_search"]
    assert len(fs) == 1
    assert fs[0]["arguments"] == {"queries": ["q1"]}
    assert len(fs[0]["output"]) == 3
    assert fs[0]["output"][0]["score"] == 0.9
    assert len(fs[0]["output"][0]["text"]) == 300
    assert [c["file_id"] for c in run.citations] == ["f1", "f2"]
    assert len(run.citations[0]["quote"]) == 200


def test_file_search_call_results_none():
    client = FakeClient([resp([fs_item(None)], '{"a": 1}')])
    run = run_agent(client, "x", "go", {})
    assert run.tool_calls == [{"name": "file_search", "arguments": {"queries": ["q1"]}, "output": []}]
    assert run.citations == []


def test_include_param_passed_on_every_call():
    call = NS(type="function_call", name="echo", arguments="{}", call_id="c1")
    client = FakeClient([resp([call]), resp([], "bad"), resp([], '{"a": 1}')])
    run_agent(client, "x", "go", {"echo": lambda: "e"})
    assert len(client.calls) == 3
    assert all(c["include"] == ["file_search_call.results"] for c in client.calls)
