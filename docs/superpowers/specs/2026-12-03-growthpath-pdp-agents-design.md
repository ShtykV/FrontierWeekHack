# GrowthPath — Multi-agent Personal Development Plans

**Date:** 2026-12-03
**Event:** Microsoft Agent-a-Thon, Level 3 (Architect) — final activity
**Status:** Design, pending approval

## 1. Intent and why

The author works on an HRM product with recruiting, people management and learning modules.
For the Agent-a-Thon we build a demo of the **learning** side: a multi-agent system that
creates and maintains a **Personal Development Plan (PDP)** for an employee from four sources:

1. internal learning materials,
2. third-party learning catalogs,
3. mentors inside the company,
4. certifications the employee holds or needs (including keeping them current).

**Success = a convincing demo for the judges, on mock data.** It is not a seed for a real
product feature. Judging criteria: **Innovation** (how original), **Usability** (how usable),
**Impact** (quantitative and qualitative effect). The submission also needs a Word/PDF
document (solution design, agent architecture, observability, evaluation, workflow) and a
short recorded presentation.

Timeline: **1 hour for a PoC**, then **1 week** to finish.

Fictional company: **Contoso** (Microsoft's standard fictional company). Product name
"GrowthPath" is a working name.

## 2. Goals, non-goals, anti-goals

**Goals**
- At least five specialised agents with distinct responsibilities, built with the Foundry SDK.
- Grounded recommendations: every internal material comes from a Foundry vector store
  (file search) with a citation; every external course, mentor and certification comes from
  a tool call against mock data.
- Fan-out / fan-in orchestration visible in traces.
- A proactive scenario: certification expiry triggers an automatic PDP update.
- Observability (App Insights traces + custom spans), evaluation (dataset + built-in and
  custom evaluators), and a Foundry portal workflow for screenshots.
- A thin UI so the demo is usable, not only a CLI.

**Non-goals**
- Integration with the real HRM, real LMS or real third-party APIs.
- Authentication, multi-tenancy, enrolment in courses, notifications by email/Teams.
- Recruiting and people-management modules.

**Anti-goals (failure even if it "works")**
- A plan that cites a course, mentor or certification that does not exist in the data.
- Any real personal or company data in data files, screenshots or the video.
- A live demo that fails or gives a very different answer each run.

**Impact metrics:** only a dev environment is available, so there are no real production
numbers. The document uses (a) **measured** numbers from evals and traces (latency, share
of items with citations, 0 invented IDs, cert coverage) and (b) **estimates**, clearly
labelled as assumptions (manager/L&D time per IDP before and after, share of lapsed
certifications). The author can replace the estimates with real figures later.

## 3. Constraints

- Reuse the lab setup: Python 3.12, repo `.venv`, `azure-ai-projects` 2.11, `openai` 3.x,
  same patterns as `factory/challenge-1-build/agents.py` (`PromptAgentDefinition`,
  `FunctionTool`, Responses API loop with `FunctionCallOutput`) and
  `factory/challenge-4-deploy/deploy.py` (`WorkflowAgentDefinition` YAML).
- Reuse the existing Foundry project, model deployment and App Insights from `factory/.env`.
  Copy it to `growthpath/.env` (`.env` is git-ignored).
- Model: `MODEL_DEPLOYMENT_NAME` from `.env`.
- Mock data only, all synthetic.
- **`C:\Work\hcmlms` is read-only.** It is only a reference for the real data contract.
  Nothing in that repo changes. Everything that is missing (extensions, external catalog,
  mentor capacity, cert requirements, the course lookup on IDP items) is **mocked in this
  repo** under `growthpath/data/` as extra fields or files. In the document these appear
  as "proposed extensions" for a future production integration only.

## 4. Approaches considered

| | Approach | Trade-off |
|---|---|---|
| A | Sequential Foundry portal workflow 1→2→3→4→5 | Fastest, nice screenshots; agents wait on each other; no proactive flow |
| B | Orchestrator agent calling other agents as tools | Conversational; non-deterministic, hard to evaluate and trace; risky in 1 hour |
| **C** | **Hybrid: Python orchestrator with fan-out/fan-in + scheduled certification watch + portal workflow mirror** | A bit more code; best story for innovation, traces and per-agent evaluation |

**Picked: C.** Reason: parallel specialists and a proactive trigger make the design original,
each agent stays independently testable, and traces show the fan-out clearly. The portal
workflow mirror covers the "orchestrate in Foundry" requirement visually.

## 5. Architecture

### 5.1 Agents

| # | Agent (Foundry name) | Responsibility | Tools / knowledge |
|---|---|---|---|
| 1 | `skills-gap-analyst` | Compare the employee profile with the competency matrix of the current or target role; output prioritised skill gaps | `get_employee_profile`, `get_role_competencies` (function tools) |
| 2 | `learning-curator` | For each gap, pick 1–3 learning items; prefer internal materials, add external courses where internal is missing | File search over vector store `contoso-learning-library`; `search_external_catalog` (function tool) |
| 3 | `mentor-matcher` | Pick 1–2 mentors who have the gap skills at a higher level and have capacity | `find_mentors` (function tool) |
| 4 | `certification-guardian` | Check held certifications (valid / expiring ≤ 60 days / expired) and certifications the target role requires; propose renewal or new-cert actions | `get_employee_certifications`, `get_certification_requirements` (function tools) |
| 5 | `pdp-composer` | Merge outputs of 1–4 into a 90-day PDP with milestones, time budget and citations; never invent items | No tools; input only |

All function tools run locally in Python and read JSON files (same pattern as
`check_thresholds` in the lab).

### 5.2 Information flow (on-demand PDP)

```mermaid
flowchart LR
    U[Employee / Manager request<br/>employee_id, target_role?] --> G[1 Skills Gap Analyst]
    G -- gaps JSON --> C[2 Learning Curator]
    G -- gaps JSON --> M[3 Mentor Matcher]
    G -- gaps JSON --> CG[4 Certification Guardian]
    C -- learning items JSON --> P[5 PDP Composer]
    M -- mentor matches JSON --> P
    CG -- cert actions JSON --> P
    G -- gaps JSON --> P
    P --> O[PDP: Markdown + JSON<br/>manager approval]
```

Agents 2, 3 and 4 run **in parallel** (thread pool) after agent 1.

### 5.3 Proactive flow (certification watch)

`cert_watch.py` scans all employees. For each certification that expires in ≤ 60 days (or is
expired), it runs: Certification Guardian → Learning Curator (renewal prep material) →
PDP Composer (update the existing PDP, add a "Renewal" milestone). In the demo this is a CLI
run. Production story: Azure Container Apps job or Azure Function on a timer (described in
the document, not built).

### 5.4 Data contracts between agents

Agents return JSON inside a fenced block; the orchestrator parses and validates it. On parse
failure: one retry with "return valid JSON only", then fail the stage with a clear error.

- **Gap Analyst →** `{"employee_id", "target_role", "gaps": [{"skill", "current_level", "required_level", "priority": "high|medium|low", "evidence"}]}` (levels 1–5)
- **Curator →** `{"items": [{"gap_skill", "source": "internal|external", "item_id", "title", "provider", "duration_hours", "citation"}]}`
- **Mentor Matcher →** `{"matches": [{"mentor_id", "name", "skills": [], "reason"}]}`
- **Certification Guardian →** `{"certifications": [{"cert_id", "name", "status": "valid|expiring|expired|missing", "expires_on", "action"}]}`
- **Composer →** a Dataverse-shaped draft IDP (see 5.5), plus a Markdown rendering for people:
  `{"sb_individualdevelopmentplan": {...}, "items": [sb_individualdevelopmentplanitem, ...], "citations": [...], "total_hours"}`

Agents 1–4 use the Dataverse record IDs (GUIDs) from tool output in their JSON. The
validator checks every ID against the mock data.

### 5.5 Mock data: follows the Dataverse contract of the real HRM

The mock data follows the **data contract of the real HRM** (repo `C:\Work\hcmlms`,
generated models in `Dynamics/Shared/SB.HCMLMS.Dynamics.Models/Entities/*.cs`, solution
`SMARTHCMLMSEntities`). We do not use real records, because only a dev environment is
available. Each mock file is a list of records with the **same logical names** as the
Dataverse table (`sb_*` fields, lookups as `{ "id", "logicalname", "name" }`, option sets
as numbers). Later, the mock tools can be swapped for Dataverse Web API calls without a
change to the agents.

| Mock file (`growthpath/data/`) | Dataverse table | Fields used |
|---|---|---|
| `contact.json` | `contact` (employee) | `contactid`, `fullname`, `jobtitle`, `sb_jobprofileid`, `sb_subdivisionid`, `sb_administrativemanagerid`, `sb_functionalmanagerid`, `sb_mentorid`, `sb_employmentdurationyears` |
| `sb_jobprofile.json` | `sb_jobprofile` | `sb_jobprofileid`, `sb_name`, `sb_joblevelid`, `sb_gradeid`, `sb_workhoursperweek`, `sb_areasofresponsibility` |
| `sb_competency.json`, `sb_skill.json` | `sb_competency`, `sb_skill` | name, description, `sb_competencyid`, `sb_scaleid` |
| `sb_scale.json`, `sb_grade.json` | `sb_scale`, `sb_grade` | one 1–5 proficiency scale: `sb_value`, `sb_name` |
| `sb_skilllevel.json` | `sb_skilllevel` | **required** level per job profile (`sb_jobprofileid` + `sb_requiredgradeid`); **actual** level per employee (`sb_employeeid` + `sb_actualgradeid`); **skills taught** by a course or path (`sb_learningcoursetemplateid` / `sb_learningpathtemplateid`) |
| `sb_learningpathtemplate.json` | **internal catalog, level 1: Learning Path Template** | `sb_name`, `sb_description`, `sb_duration`, `sb_coursessequencing`, `sb_averagerating`, `sb_certificatetemplateid`, `sb_ispublic` |
| `sb_learningcoursetemplate.json` | **level 2: Learning Course Template** (may belong to a path) | `sb_learningpathtemplateid`, `sb_name`, `sb_description`, `sb_duration`, `sb_order`, `sb_modulessequencing`, `sb_averagerating`, `sb_certificatetemplateid` |
| `sb_learningmoduletemplate.json` | **level 3: Learning Module Template** (belongs to a course) | `sb_learningcoursetemplateid`, `sb_name`, `sb_description`, `sb_duration`, `sb_order`, `sb_coursetypecode` (SCORM / Quiz / Video / …), `sb_passingpercent` |
| `sb_learningpath.json`, `sb_learningcourse.json`, `sb_module.json` | **learning history**: instances assigned to an employee | `sb_employeeid`, template lookup, `statuscode`, `sb_progresspercentage`, `sb_completiondate`, `sb_result`, `sb_enddate` (deadline), `sb_isexpired`, `sb_selfassigned` |
| `library/*.md` | full text for RAG: one file per course template (course description + its module descriptions + material summaries) | uploaded to the vector store `contoso-learning-library`; file name = course template ID, so citations resolve to records |
| `sb_certificate.json` | `sb_certificate` | `sb_contactid`, `sb_name`, `sb_issuedbyid`, `sb_dateofissue`, `sb_expirationdate`, `sb_perpetual`, `sb_learningcourseid` |
| `sb_certificatetemplate.json`, `sb_issuingorganization.json` | certificate catalog | `sb_validityperiodmonth`, `sb_perpetual`, `sb_issuedbyid` (fictional issuers) |
| `sb_developmentmethod.json` | `sb_developmentmethod` | e.g. Internal course, External course, Mentoring, Certification, On-the-job project |
| `sb_individualdevelopmentplantemplate.json` + `...itemtemplate.json` | IDP templates per job profile | `sb_jobprofileid`, `sb_idpobjectiveid`; items: `sb_developmentmethodid`, `sb_durationdays`, `sb_startdateoffsetdays`, `sb_isrequired` |
| `sb_idpobjective.json` | `sb_idpobjective` | e.g. Promotion, Role change, Onboarding, Certification renewal |
| `sb_individualdevelopmentplan.json` (+ items) | existing IDPs | so that cert watch can update an existing plan |

**Rules for internal learning (Curator):**
- Recommend at the **course** level by default. Recommend a **path** when one path covers
  two or more gaps. Mention a single **module** only for a narrow gap ("take only module X").
- Use the learning history: do not recommend what the employee already completed. Continue
  what is in progress (show the progress %). Flag overdue or expired assignments.
- Skills taught by a course or path come from `sb_skilllevel` rows linked to the course or
  path template. RAG over `library/*.md` adds the "why this course" text and the citation.
- An IDP item has no lookup to a course template. The template ID goes into
  `sb_description`. A proposed extension is a lookup `sb_learningcoursetemplateid` on
  `sb_individualdevelopmentplanitem`, so that approval can create the `sb_learningcourse`
  assignment.

**Extensions that are not in the Dataverse contract.** These are marked as such in the
document as proposed schema additions:
- `external_catalog.json`: third-party courses from **fictional** providers. Production
  path: an `sb_learningcoursetemplate` with an external flag, or a connector.
- `certification_requirements.json`: required certificate templates per job profile.
  There is no such link in the schema today.
- Mentor capacity and timezone on `contact` (the schema has only `sb_mentorid`). Mentor
  candidates = contacts with a high **actual** `sb_skilllevel` in the gap skill.
- Learning time budget: by default 10% of `sb_workhoursperweek`.

**Output = a draft `sb_individualdevelopmentplan`** with `statuscode = 1 (Draft)`,
`sb_contactid`, `sb_positionid`, `sb_idptemplateid`, `sb_idpobjectiveid`, `sb_startdate`,
`sb_enddate` (+90 days), `sb_description` (summary + citations), and items
`sb_individualdevelopmentplanitem` with `sb_developmentmethodid`, `sb_name`, `sb_description`,
`sb_startdate`, `sb_enddate`, `sb_isrequired`, `statuscode = 1 (Not started)`. The manager
approval maps to the existing IDP lifecycle (Draft → Sent For Review → Sent For Approval →
Execution) and the existing approval flow. The demo stops at Draft. The document shows how
the system moves the plan to "Sent For Approval".

The IDP template of the job profile is the **baseline**: required template items always go
into the plan. Agents add personalised items on top of it.

Scale of the mock: ~12 employees, ~5 job profiles, ~25 skills, ~5 path templates, ~20
course templates, ~60 module templates, learning history for every employee (completed, in
progress, overdue), ~20 library docs (one per course template), ~10 certificate templates, ~40 external courses. At least 3 certificates
expire ≤ 60 days after `AS_OF_DATE` and 1 has already expired.

Demo personas: 3 hand-picked employees with clear stories (promotion to senior, role switch
to data engineering, certification about to expire). All names and organisations are
fictional (Contoso).

### 5.6 Code layout

```
growthpath/
  .env                      (copy of factory/.env, git-ignored)
  data/                     mock data + library/*.md
  tools.py                  local function tools over JSON files
  agents.py                 agent definitions (prompts, tools), create/update via create_version
  knowledge.py              create/refresh vector store from data/library
  orchestrator.py           on-demand PDP: 1 → (2,3,4 parallel) → 5; JSON validation
  cert_watch.py             proactive flow
  tracing.py                AIProjectInstrumentor + Azure Monitor + custom spans
  workflow_portal.py        WorkflowAgentDefinition mirror (sequential) for the portal
  evaluation/
    dataset.jsonl           test scenarios
    run_eval.py             built-in + custom evaluators
  app.py                    thin UI
  output/                   generated PDPs (git-ignored)
  README.md
```

## 6. Production-readiness plan

### 6.1 Observability
- `AIProjectInstrumentor().instrument()` + `configure_azure_monitor` (as in challenge 2),
  message content capture on in dev, off in "prod" mode.
- One parent span `pdp.generate` per request, child spans per stage (`gap_analysis`,
  `curation`, `mentor_match`, `cert_check`, `compose`) with attributes: employee id
  (synthetic), gap count, item count, tool call count, JSON-retry flag, latency.
- Metrics to show: latency per agent and end-to-end, tokens per agent, tool call error rate,
  JSON-parse retry rate, share of items with citations.
- Used to diagnose: which agent is slow, which agent hallucinates IDs, which tool fails.

### 6.2 Evaluation
- Dataset: ~20 scenarios (employee + request) with expected gaps, allowed item IDs and
  expected cert actions. Includes edge cases: no gaps, no internal material for a skill, no
  mentor with capacity, expired cert, unknown employee id.
- Built-in evaluators (Foundry / `azure-ai-evaluation`): groundedness (curator vs retrieved
  docs), relevance, coherence, fluency, task adherence, tool call accuracy.
- Custom code evaluators: **no invented IDs** (every item/mentor/cert ID exists in data),
  **gap coverage** (every high-priority gap has ≥ 1 item), **cert coverage** (every
  expiring/expired cert has an action), **time budget** (total hours fit the employee budget).
- Lifecycle: run on every prompt change locally; describe CI gate (GitHub Action on PR,
  fail if a custom evaluator drops below threshold) and continuous evaluation on sampled
  production traces.

### 6.3 Governance and reliability
- Deterministic tools and data; low temperature where supported; strict JSON contracts;
  validators reject invented IDs before the Composer runs.
- Agents versioned with `create_version`; prompts in code under git.
- Default Foundry content safety; no sensitive HR data (no salary, health, performance
  ratings in free text).
- Human in the loop: the PDP is a **draft** for manager approval.
- Grounding: internal materials via file search with citations; everything else only from
  tool output.

## 7. Delivery plan

**PoC (1 hour)**
- Minimal data: 3 demo employees, 3 roles, ~10 external courses, ~6 library docs.
- Agents 1, 2 (with file search), 5; sequential orchestrator; tracing on.
- One end-to-end PDP printed for a demo persona.

**Week**
- Full data set, agents 3 and 4, parallel fan-out, JSON validation and retry.
- `cert_watch.py` proactive flow.
- Portal workflow mirror + screenshots.
- Evaluation dataset, built-in + custom evaluators, results table.
- Thin UI.
- Submission document (Word/PDF) with diagrams, screenshots of traces and eval results.
- Script and outline for the recorded presentation.

**Parallel work with sub-agents:** data generation, library docs, tool code, eval dataset
and document drafts are independent and go to faster sub-agents; agent prompts,
orchestrator and integration stay with the main session.

## 8. Decisions and open items

**Calls made by Claude (correct if wrong)**
- Project folder `growthpath/` at repo root; fictional company Contoso; fictional providers.
- Submission = document + video. The code stays in this repo with its own
  `growthpath/README.md`. No separate public repo, unless the author asks for one.
- The Dataverse table and field names come from the author's product. Before the
  document or video is shared, **the author decides** whether these names may be shown or
  must be replaced with neutral aliases.
- 5 agents as listed; JSON contracts as listed.
- Parallelism via `concurrent.futures.ThreadPoolExecutor` with the sync SDK.
- 60-day expiry window; 90-day PDP horizon.
- UI: Streamlit (one page: pick employee → generate → show PDP and per-agent outputs).

- **As-of date:** a constant `AS_OF_DATE = 2026-12-03` in config. Mock data, cert watch and
  evaluators all use it, so the data does not go stale before judging.
- **Demo stability:** the orchestrator has a `--replay` mode. Each live run saves the
  per-agent outputs to `output/runs/<employee_id>.json`. Replay mode serves the saved
  outputs, and the UI has a Live / Replay toggle. Use Live for traces and the video. Keep
  Replay as a fallback for a live session.
- **Portal workflow mirror:** used for portal screenshots and portal traces. It is
  sequential (1→2→3→4→5). The document says that the parallel fan-out runs in the Python
  orchestrator. Server-side runs cannot call local function tools. Do not spend more than
  about 1 hour to make the mirror run end to end. If it does not run, show the canvas and
  explain this limit.
- **Cert watch and the existing PDP:** read `output/pdp/<employee_id>.json`. If the file
  does not exist, run the full on-demand pipeline first. The Composer gets the old PDP JSON
  and the new Guardian and Curator outputs. It keeps the old milestones and adds or updates
  only the "Renewal" milestone. This is a second Composer mode, selected in the input
  message. It is not a separate agent.
- **Foundry readiness:** the PoC checks the vector store and file search first. If they are
  not available, use local keyword retrieval over `library/*.md` and pass the snippets with
  citations. Evaluation uses the same model deployment as the judge. Parallel calls use a
  maximum of 3 workers.
- **Environment:** take only the variables that the code needs from `factory/.env`.

**Left to the builder**
- Exact prompt wording, file names inside `data/`, retry details, UI layout.
