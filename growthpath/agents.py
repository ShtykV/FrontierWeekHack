"""Foundry agent definitions for GrowthPath and the deploy entry point.

Run `python -m growthpath.agents` to deploy all five agents (needs growthpath/.env).
"""

from dataclasses import dataclass, field
from pathlib import Path

from growthpath.config import settings
from growthpath.tools import TOOL_DESCRIPTIONS, TOOL_SCHEMAS

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
AGENT_TEMPERATURE = 0.2  # gpt-4.1-mini agents only; o4-mini (reasoning) takes no temperature


# Labelled input lines the orchestrator sends to each agent (prompts must name them).
INPUT_LABELS: dict[str, list[str]] = {
    "skills-gap-analyst": ["EMPLOYEE_ID", "TARGET_JOB_PROFILE_ID"],
    "learning-curator": ["EMPLOYEE_ID", "TARGET_JOB_PROFILE_ID", "GAPS_JSON"],
    "mentor-matcher": ["EMPLOYEE_ID", "TARGET_JOB_PROFILE_ID", "GAPS_JSON"],
    "certification-guardian": ["EMPLOYEE_ID", "TARGET_JOB_PROFILE_ID", "GAPS_JSON"],
    "pdp-composer": ["EMPLOYEE_ID", "TARGET_JOB_PROFILE_ID", "GAPS_JSON", "LEARNING_JSON", "MENTORS_JSON",
                     "CERTIFICATIONS_JSON", "IDP_TEMPLATE_JSON", "AS_OF_DATE", "STAGE_ERRORS", "RULE"],
}


@dataclass
class AgentSpec:
    name: str
    prompt_file: str
    tools: list[str] = field(default_factory=list)
    file_search: bool = False
    model_env: str = "MODEL_DEPLOYMENT_NAME"


AGENT_SPECS: dict[str, AgentSpec] = {s.name: s for s in (
    AgentSpec("skills-gap-analyst", "skills_gap_analyst.md",
              ["get_employee_profile", "get_skill_gaps", "get_idp_template"]),
    AgentSpec("learning-curator", "learning_curator.md",
              ["find_internal_learning", "search_external_catalog"], file_search=True),
    AgentSpec("mentor-matcher", "mentor_matcher.md", ["find_mentors"]),
    AgentSpec("certification-guardian", "certification_guardian.md",
              ["get_employee_certificates", "get_certification_requirements"]),
    AgentSpec("pdp-composer", "pdp_composer.md", [], model_env="COMPOSER_MODEL_DEPLOYMENT_NAME"),
)}


def resolve_model(spec: AgentSpec) -> str:
    cfg = settings()
    return cfg.get(spec.model_env) or cfg["MODEL_DEPLOYMENT_NAME"]


def _function_tools(spec: AgentSpec) -> list:
    from azure.ai.projects.models import FunctionTool
    return [FunctionTool(name=t, description=TOOL_DESCRIPTIONS[t], parameters=TOOL_SCHEMAS[t], strict=False)
            for t in spec.tools]


def deploy_agents(only: list[str] | None = None) -> dict[str, str]:
    """Create a new version of each agent in Foundry. Returns name -> version."""
    from azure.ai.projects import AIProjectClient
    from azure.ai.projects.models import FileSearchTool, PromptAgentDefinition
    from azure.identity import DefaultAzureCredential

    from growthpath.knowledge import ensure_vector_store

    names = only or list(AGENT_SPECS)
    unknown = [n for n in names if n not in AGENT_SPECS]
    if unknown:
        raise ValueError(f"unknown agent(s): {unknown}; valid: {list(AGENT_SPECS)}")
    cfg = settings()
    client = AIProjectClient(endpoint=cfg["PROJECT_CONNECTION_STRING"], credential=DefaultAzureCredential())
    versions: dict[str, str] = {}
    vector_store_id = None
    for name in names:
        spec = AGENT_SPECS[name]
        tools = _function_tools(spec)
        if spec.file_search:
            if vector_store_id is None:
                vector_store_id = ensure_vector_store(client.get_openai_client())
            tools.append(FileSearchTool(vector_store_ids=[vector_store_id]))
        model = resolve_model(spec)
        kwargs = {} if spec.model_env == "COMPOSER_MODEL_DEPLOYMENT_NAME" else {"temperature": AGENT_TEMPERATURE}
        agent = client.agents.create_version(
            agent_name=spec.name,
            definition=PromptAgentDefinition(
                model=model,
                instructions=(PROMPTS_DIR / spec.prompt_file).read_text(encoding="utf-8"),
                tools=tools,
                **kwargs,
            ),
        )
        versions[name] = str(agent.version)
    return versions


def main() -> None:
    for name, version in deploy_agents().items():
        print(f"{name} -> {version}")


if __name__ == "__main__":
    main()
