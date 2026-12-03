# GrowthPath

GrowthPath drafts an Individual Development Plan (IDP) for an employee.
Five Microsoft Foundry agents work together. They read mock HRM data through function tools.
The result is a Dataverse-shaped IDP (JSON) and a Markdown version for the manager to approve.
Built for the Microsoft Agent-a-Thon.

## Architecture

```mermaid
flowchart LR
    U[Employee / Manager request<br/>employee, target role?] --> G[1 Skills Gap Analyst]
    G -- gaps JSON --> C[2 Learning Curator]
    G -- gaps JSON --> M[3 Mentor Matcher]
    G -- gaps JSON --> CG[4 Certification Guardian]
    C --> GR{{Guardrail<br/>drop completed courses,<br/>cap hours at 10% budget}}
    GR -- learning items JSON --> P[5 PDP Composer]
    M -- mentor matches JSON --> P
    CG -- cert actions JSON --> P
    G -- gaps JSON --> P
    P --> V[ID validator<br/>checks every ID in the data]
    V --> O[IDP: Markdown + JSON<br/>manager approval]
```

Agents 2, 3 and 4 run in parallel after agent 1. Use `--sequential` to run them one by one.
The guardrail (`guard_learning` in `orchestrator.py`) is plain code, not an LLM.

## Agents

| Agent | Model | Tools |
|---|---|---|
| `skills-gap-analyst` | gpt-4.1-mini | `get_employee_profile`, `get_skill_gaps` |
| `learning-curator` | gpt-4.1-mini | `find_internal_learning`, `search_external_catalog`, `file_search` (vector store `contoso-learning-library`) |
| `mentor-matcher` | gpt-4.1-mini | `find_mentors` |
| `certification-guardian` | gpt-4.1-mini | `get_employee_certificates`, `get_certification_requirements` |
| `pdp-composer` | gpt-oss-120b | none |

Models come from `MODEL_DEPLOYMENT_NAME` (agents 1-4) and `COMPOSER_MODEL_DEPLOYMENT_NAME` (composer).

## Data

All data is synthetic (company Contoso, fictional providers). It lives in `growthpath/data/`.
The tables and field names follow a real Dataverse contract (`sb_*` tables, same logical names).
The tools can later call the Dataverse Web API without a change to the agents.
The `hcmlms` repo that defines this contract is not part of this repo.
The "as of" date is fixed: 2026-12-03.

## Setup

Run all commands from the repo root. You need Python 3.12 and an Azure login (`az login`).

1. Deploy the Foundry project, models and Application Insights.
   On Windows Git Bash, set `MSYS_NO_PATHCONV=1` first.

   ```bash
   MSYS_NO_PATHCONV=1 bash factory/challenge-0-setup/deploy.sh
   ```

2. Create a virtual environment and install the packages.

   ```bash
   python -m venv .venv
   .venv/Scripts/python -m pip install -r growthpath/requirements.txt   # Linux/macOS: .venv/bin/python
   ```

3. Create `growthpath/.env` (git-ignored) with these keys:

   | Key | Meaning |
   |---|---|
   | `PROJECT_CONNECTION_STRING` | Foundry project endpoint |
   | `MODEL_DEPLOYMENT_NAME` | model for agents 1-4 (gpt-4.1-mini) |
   | `COMPOSER_MODEL_DEPLOYMENT_NAME` | model for the composer (gpt-oss-120b) |
   | `APPLICATIONINSIGHTS_CONNECTION_STRING` | trace export |
   | `AZURE_EXPERIMENTAL_ENABLE_GENAI_TRACING` | set `true` |
   | `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT` | set `true` |

4. Upload the learning library to a vector store.

   ```bash
   .venv/Scripts/python -m growthpath.knowledge
   ```

5. Create the five agents in Foundry.

   ```bash
   .venv/Scripts/python -m growthpath.agents
   ```

## Demo

Live runs call Azure. Each successful run is saved to `growthpath/output/runs/`. A failed run goes to `<contact_id>.failed.json` and keeps the last good run for Replay.

```bash
# Persona 1: gaps toward a senior role, completed course must not be recommended
.venv/Scripts/python -m growthpath.orchestrator --employee maya-chen --target senior-backend-engineer

# Persona 2: gap with no internal course (external catalog), learning path
.venv/Scripts/python -m growthpath.orchestrator --employee daniel-okafor --target data-engineer

# Persona 3: certificates that expire or are expired
.venv/Scripts/python -m growthpath.orchestrator --employee sofia-novak

# Proactive flow: scan all certificates and update plans (Guardian, Curator, Composer)
.venv/Scripts/python -m growthpath.cert_watch

# Show a saved run again, no Azure calls
.venv/Scripts/python -m growthpath.orchestrator --employee maya-chen --replay

# Web UI (Replay mode needs saved runs; Live mode calls Azure)
.venv/Scripts/python -m streamlit run growthpath/app.py
```

Other flags: `--sequential` runs agents 2-4 one by one.
An unknown employee prints "employee not found" and the valid slugs. No agent runs.

## Tests

```bash
.venv/Scripts/python -m pytest growthpath/tests -q
```

The tests need no Azure access.

## Evaluation

`growthpath/evaluation/` has a dataset (`dataset.jsonl`), custom code evaluators and Azure AI Evaluation built-ins.
Custom: `no_invented_ids`, `gap_coverage`, `cert_coverage`, `within_time_budget`, `no_completed_recommended`, `error_handled`.
Built-in (judge model): groundedness, relevance, coherence, task adherence, tool call accuracy.

```bash
# Live run of all cases, built-ins included, results logged to the Foundry project
.venv/Scripts/python -m growthpath.evaluation.run_eval

# Replay saved runs from output/eval/runs, no agent calls
.venv/Scripts/python -m growthpath.evaluation.run_eval --replay

# Custom evaluators only, no Azure (this is the CI command)
.venv/Scripts/python -m growthpath.evaluation.run_eval --replay --custom-only \
  --runs-dir growthpath/evaluation/fixtures/runs --no-foundry \
  --cases persona-maya-chen,persona-daniel-okafor,persona-sofia-novak \
  --fail-below no_invented_ids=1.0 --fail-below gap_coverage=0.8
```

Live evaluation saves its runs to `growthpath/output/eval/runs/<case_id>.json`, never to `output/runs/`, so it does not overwrite the demo runs. Replay reads the same folder (or `--runs-dir`) and reports a run whose target profile differs from the case as a stale run.
Results go to `growthpath/output/eval/` (`results.json`, `summary.md`).
Results before and after the guardrails: [submission/eval-before-after.md](../submission/eval-before-after.md).

### CI gate

The workflow `.github/workflows/growthpath-eval.yml` runs on pull requests that change `growthpath/**`.
It runs the unit tests and then the custom-only replay above.
`growthpath/output/` is git-ignored, so CI replays the saved runs in `growthpath/evaluation/fixtures/runs/`.
The gate fails when the mean of `no_invented_ids` is below 1.0 or the mean of `gap_coverage` is below 0.8.
After a prompt or agent change, run the personas live and copy the new `output/runs/<contact_id>.json` files into the fixtures folder as `persona-maya-chen.json`, `persona-daniel-okafor.json` and `persona-sofia-novak.json` (the case ids).

## Observability

With `APPLICATIONINSIGHTS_CONNECTION_STRING` set, traces go to Application Insights.
Each run has one root span and one span per stage.

| Span | Stage |
|---|---|
| `pdp.generate` | whole IDP run (root) |
| `pdp.gap_analysis` | Skills Gap Analyst |
| `pdp.curation` | Learning Curator |
| `pdp.mentor_match` | Mentor Matcher |
| `pdp.cert_check` | Certification Guardian |
| `pdp.compose` | PDP Composer |
| `pdp.cert_watch` | certificate watch (root) |

Spans carry attributes with the `growthpath.` prefix (latency, tokens, JSON retry, tool call count, citation count, errors).
Every saved run stores its `trace_id`.

## Known limits

- The Foundry portal workflow `growthpath-idp-workflow` cannot run local function tools.
  It shows the design only. The real runtime is the Python orchestrator.
  Details: [submission/notes.md](../submission/notes.md).
- The data is mock data. No real employee records are used.
- LLM judge scores come from single runs and vary between runs.
- The CI gate checks saved runs. It does not call the agents.
