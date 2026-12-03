"""Foundry portal workflow mirror: five GrowthPath agents in sequence.

The Python orchestrator is the real runtime (fan-out, local function tools).
This workflow only shows the same stages in the Foundry portal.
"""

import sys
import time

from growthpath.config import settings

WORKFLOW_NAME = "growthpath-idp-workflow"
STEPS = [
    ("step_gap", "skills-gap-analyst"),
    ("step_curator", "learning-curator"),
    ("step_mentor", "mentor-matcher"),
    ("step_guardian", "certification-guardian"),
    ("step_composer", "pdp-composer"),
]


def build_yaml(name: str) -> str:
    lines = [
        "kind: Workflow",
        f"name: {name}",
        "description: GrowthPath IDP - gap, learning, mentor, certification, compose",
        "trigger:",
        "  kind: OnConversationStart",
        "  id: trigger_start",
        "  actions:",
    ]
    for step_id, agent in STEPS:
        lines += [
            "    - kind: InvokeAzureAgent",
            f"      id: {step_id}",
            "      agent:",
            f"        name: {agent}",
            "      conversationId: =System.ConversationId",
            "      input:",
            '        messages: ""',
            "      output:",
            "        autoSend: true",
        ]
    lines += ["    - kind: EndConversation", "      id: step_end"]
    return "\n".join(lines) + "\n"


def _client():
    from azure.ai.projects import AIProjectClient
    from azure.identity import DefaultAzureCredential

    return AIProjectClient(
        endpoint=settings()["PROJECT_CONNECTION_STRING"],
        credential=DefaultAzureCredential(),
        allow_preview=True,
    )


def create_workflow(name: str = WORKFLOW_NAME) -> str:
    from azure.ai.projects.models import WorkflowAgentDefinition

    client = _client()
    result = client.agents.create_version(
        agent_name=name,
        definition=WorkflowAgentDefinition(workflow=build_yaml(name)),
        description="GrowthPath IDP workflow (portal mirror of the Python orchestrator)",
    )
    print(f"Workflow agent: {result.name} (version {result.version})")
    client.close()
    return result.name


def run_workflow(name: str = WORKFLOW_NAME,
                 query: str = "Build an IDP for employee maya-chen (Maya Chen)") -> str:
    client = _client()
    oc = client.get_openai_client()
    conv = oc.conversations.create()
    resp = oc.responses.create(
        conversation=conv.id,
        extra_body={"agent_reference": {"name": name, "type": "agent_reference"}},
        input=query,
        background=True,
    )
    print(f"Response {resp.id} status={resp.status}")
    text = ""
    for i in range(15):
        time.sleep(8)
        r = oc.responses.retrieve(resp.id)
        print(f"[{i + 1}] status={r.status} types={[getattr(o, 'type', '?') for o in r.output]}")
        if r.status in ("completed", "failed", "cancelled", "incomplete"):
            text = r.output_text or ""
            if r.status != "completed":
                print("error:", getattr(r, "error", None))
            break
    print(text[:2000])
    oc.conversations.delete(conversation_id=conv.id)
    client.close()
    return text


if __name__ == "__main__":
    wf = create_workflow()
    if "--run" in sys.argv:
        run_workflow(wf)
