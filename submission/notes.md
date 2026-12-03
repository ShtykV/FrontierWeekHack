# Notes

## Foundry portal workflow

Name: `growthpath-idp-workflow` (version 1).
Create it with: `python -m growthpath.workflow_portal`.

Open it in the portal:
1. Open the Foundry project `growthpath`.
2. Go to Build -> Agents (filter kind: workflow).
3. Open `growthpath-idp-workflow`.
4. The workflow shows 5 agent nodes in order, then End:
   skills-gap-analyst -> learning-curator -> mentor-matcher -> certification-guardian -> pdp-composer.
5. Take screenshots into `submission/images/`.

## Limitation

The five agents use local function tools. A server-side workflow cannot run local code.

Observed run ("Build an IDP for employee maya-chen (Maya Chen)", Responses API):
- The response ends as `completed` after about 8 seconds.
- Output has no text. It has only `function_call` items:
  `get_employee_profile` and `get_skill_gaps` (first agent).
- Nobody returns the tool results, so the workflow does not reach agent 2.

Result: the portal workflow shows the orchestration design only.
The real runtime is the Python orchestrator, which runs the function tools locally and uses fan-out.
