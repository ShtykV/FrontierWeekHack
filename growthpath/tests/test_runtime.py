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
