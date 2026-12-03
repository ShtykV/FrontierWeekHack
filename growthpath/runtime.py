"""Agent runtime: Responses API function-call loop, JSON contract, citations."""

import json
import re
import time
from dataclasses import dataclass, field
from typing import Callable

ToolFn = Callable[..., str]

RETRY_PROMPT = "Return only valid JSON in one ```json block, same content."
_FENCE_RE = re.compile(r"```json\s*(.*?)```", re.DOTALL | re.IGNORECASE)


class StageError(Exception):
    def __init__(self, stage: str, reason: str):
        super().__init__(f"Stage '{stage}' failed: {reason}")
        self.stage = stage
        self.reason = reason


def stage_error(stage: str, data: dict) -> str | None:
    """Error text when an agent returned a bare {"error": ...} object (no contract keys), else None."""
    if not isinstance(data, dict) or "error" not in data:
        return None
    if any(isinstance(v, (list, dict)) for k, v in data.items() if k != "error"):
        return None
    return f"Stage '{stage}' failed: agent returned an error: {data['error']}"


@dataclass
class AgentRun:
    agent: str
    text: str
    data: dict
    tool_calls: list[dict] = field(default_factory=list)
    citations: list[dict] = field(default_factory=list)
    latency_ms: int = 0
    tokens: int = 0
    json_retry: bool = False


def extract_json(text: str) -> dict:
    """Parse the last fenced json block, or the whole text, as a JSON object."""
    blocks = _FENCE_RE.findall(text or "")
    candidate = blocks[-1] if blocks else (text or "")
    try:
        data = json.loads(candidate.strip())
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError(f"invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("JSON root must be an object")
    return data


INCLUDE = ["file_search_call.results"]


def _record_file_search(response, tool_calls: list[dict], citations: list[dict]) -> None:
    seen = {c.get("file_id") for c in citations}
    for item in getattr(response, "output", None) or []:
        if getattr(item, "type", None) != "file_search_call":
            continue
        output = []
        for r in getattr(item, "results", None) or []:
            text = getattr(r, "text", None) or ""
            file_id = getattr(r, "file_id", None)
            filename = getattr(r, "filename", None)
            output.append({"file_id": file_id, "filename": filename,
                           "score": getattr(r, "score", None), "text": text[:300]})
            if file_id not in seen:
                seen.add(file_id)
                citations.append({"file_id": file_id, "filename": filename, "quote": text[:200]})
        tool_calls.append({"name": "file_search",
                           "arguments": {"queries": list(getattr(item, "queries", None) or [])},
                           "output": output})


def _collect_citations(response, citations: list[dict]) -> None:
    for item in getattr(response, "output", None) or []:
        if getattr(item, "type", None) != "message":
            continue
        for part in getattr(item, "content", None) or []:
            for ann in getattr(part, "annotations", None) or []:
                if getattr(ann, "type", None) != "file_citation":
                    continue
                citations.append({
                    "file_id": getattr(ann, "file_id", None),
                    "filename": getattr(ann, "filename", None),
                    "quote": getattr(ann, "quote", None),
                })


def run_agent(openai_client, agent_name: str, input_text: str, tools: dict[str, ToolFn]) -> AgentRun:
    started = time.perf_counter()
    extra = {"agent_reference": {"name": agent_name, "type": "agent_reference"}}
    tool_calls: list[dict] = []
    citations: list[dict] = []
    tokens = 0
    conversation = openai_client.conversations.create()

    def turn(payload):
        """One model turn, plus the function-call loop until no calls remain."""
        nonlocal tokens
        response = openai_client.responses.create(
            input=payload, conversation=conversation.id, extra_body=extra,
            include=INCLUDE)
        while True:
            tokens += getattr(getattr(response, "usage", None), "total_tokens", 0) or 0
            _collect_citations(response, citations)
            _record_file_search(response, tool_calls, citations)
            calls = [i for i in response.output if getattr(i, "type", None) == "function_call"]
            if not calls:
                return response.output_text
            outputs = []
            for item in calls:
                try:
                    args = json.loads(item.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                fn = tools.get(item.name)
                if fn is None:
                    result = json.dumps({"error": f"Unknown tool '{item.name}'"})
                else:
                    try:
                        result = fn(**args)
                    except Exception as exc:  # report tool errors to the model
                        result = json.dumps({"error": f"{type(exc).__name__}: {exc}"})
                tool_calls.append({"name": item.name, "arguments": args, "output": result})
                outputs.append({"type": "function_call_output", "call_id": item.call_id, "output": result})
            response = openai_client.responses.create(
                input=outputs, conversation=conversation.id, extra_body=extra,
            include=INCLUDE)

    try:
        text = turn(input_text)
        retried = False
        try:
            data = extract_json(text)
        except ValueError:
            retried = True
            text = turn(RETRY_PROMPT)
            try:
                data = extract_json(text)
            except ValueError as exc:
                raise StageError(agent_name, f"invalid JSON after retry: {exc}") from exc
    finally:
        try:
            openai_client.conversations.delete(conversation_id=conversation.id)
        except Exception:
            pass

    return AgentRun(
        agent=agent_name, text=text, data=data, tool_calls=tool_calls,
        citations=citations, latency_ms=int((time.perf_counter() - started) * 1000),
        tokens=tokens, json_retry=retried,
    )
