<!-- TODO(author): confirm sb_* names may be shown, else alias -->
# GrowthPath: multi-agent Personal Development Plans

Microsoft Agent-a-Thon, Level 3 (Architect). Final activity: design and deliver a multi-agent solution.

All people, companies and data in this document are fictional (company: Contoso). The data is mock data.

## Summary

GrowthPath builds and maintains a 90-day Personal Development Plan (PDP) for an employee. Five specialised agents do the work. A Python orchestrator runs them in parallel where possible. Code guardrails check every result before a manager sees it.

The plan is always a **draft**. The manager approves it.

Key results from the evaluation (5 cases, live run after guardrails):

- 0 invented IDs. Every course, mentor and certificate exists in the data.
- Every expiring or expired certificate gets an action.
- Every plan fits the learning time budget (10% of work hours).
- Groundedness 5.0 of 5, relevance 5.0 of 5, tool call accuracy 5.0 of 5.

## Step 1. Design the solution

### Business problem

Contoso has an HR product with recruiting, people management and learning modules. Development plans are a manual job:

- A manager must compare skills with the role, search the course library, find a mentor and check certificates.
- A person in Learning and Development (L&D) must keep the catalog and the plans in sync.
- Certificates expire. Nobody warns the employee in time.
- Plans go stale after the first quarter.

The result is slow plans, weak plans and lapsed certificates.

### Intended users

| User | What they need | What GrowthPath gives |
|---|---|---|
| Employee | A clear plan with realistic hours | A 90-day plan with milestones, courses, a mentor and certificate steps |
| Manager | A fast draft to review and approve | A draft plan with reasons and citations. No blank page |
| L&D specialist | Plans that use the internal catalog | Internal material first, external courses only where there is a gap in the catalog |

### The agents

There are five agents. Each has one job and its own tools. Agents 1 to 4 run on `gpt-4.1-mini`. The composer runs on `gpt-oss-120b`.

| # | Agent | Responsibility | Tools and knowledge |
|---|---|---|---|
| 1 | `skills-gap-analyst` | Compare the employee skills with the current or target role. Output prioritised gaps | `get_employee_profile`, `get_skill_gaps` |
| 2 | `learning-curator` | For each gap, pick internal courses or paths. Add external courses only if internal material is missing. Use learning history | File search over the vector store `contoso-learning-library`; `find_internal_learning`, `search_external_catalog` |
| 3 | `mentor-matcher` | Pick 1 or 2 mentors with a higher skill level and free capacity | `find_mentors` |
| 4 | `certification-guardian` | Check held certificates (valid, expiring in 60 days or less, expired). Check what the target role requires. Propose renew or obtain actions | `get_employee_certificates`, `get_certification_requirements` |
| 5 | `pdp-composer` | Merge outputs 1 to 4 into a 90-day plan. Never invent items | No tools. Input only |

Notes:

- The function tools run locally in Python and read the mock data files.
- Each agent gets only the tools it needs.
- Agents 1 to 4 use temperature 0.2.
- Model choice. The trial quota is limited. The first design used `o4-mini` for the composer, but that model is deprecated. `gpt-oss-120b` is available and works for a pure writing task. The composer has no tools, so it does not need strong tool calling.
- The prompts are in `growthpath/prompts/` and sit under git.

### Why multi-agent is better than one agent

| Question | One big agent | Five specialised agents |
|---|---|---|
| Prompt size and focus | One long prompt with many rules | Short prompts with one rule set each |
| Tools | One agent sees all tools and picks the wrong one | Each agent sees only its tools |
| Speed | All steps in sequence | Agents 2, 3 and 4 run in parallel |
| Testing | You can only test the final plan | You can test each agent and each stage |
| Diagnosis | "The plan is bad", no cause | The trace shows which agent failed |
| Change | A prompt change can break everything | You change and test one agent |

The evaluation gave a real example. The gap analyst called a tool twice. The per-agent tool call score showed it (2.75). We removed the duplicate tool from that agent. The score went to 5.0. A single-agent design would hide this problem.

### Information flow

```mermaid
flowchart LR
    U["Request<br/>employee, optional target role"] --> G["1 Skills Gap Analyst"]
    G -- gaps JSON --> C["2 Learning Curator<br/>(file search + tools)"]
    G -- gaps JSON --> M["3 Mentor Matcher"]
    G -- gaps JSON --> CG["4 Certification Guardian"]
    C -- learning JSON --> GR{{"Guardrail<br/>drop completed, cap hours"}}
    GR --> P["5 PDP Composer"]
    M -- mentors JSON --> P
    CG -- certificate actions JSON --> P
    G -- gaps JSON --> P
    P --> N["normalize_idp<br/>code owns dates, ids, status"]
    N --> V["validate_idp_draft"]
    V --> O["Draft IDP<br/>JSON + Markdown<br/>manager approval"]
    D[("Mock Dataverse data<br/>+ vector store")] -.-> G
    D -.-> C
    D -.-> M
    D -.-> CG
```

Agents talk to each other only through JSON. The orchestrator parses each JSON block. If parsing fails, it retries once with "return valid JSON only". If it fails again, that stage fails with a clear message. The composer then gets the list of stage errors and writes a partial plan.

## Dataverse mapping and proposed extensions

The mock data follows the data contract of the HR product. Each file uses the same logical names as the Dataverse table. Later, the mock tools can be replaced by Dataverse Web API calls. The agents do not change.

| Mock file | Dataverse table | Used for |
|---|---|---|
| `contact.json` | `contact` | Employee, job profile, managers, mentor |
| `sb_jobprofile.json` | `sb_jobprofile` | Role, work hours per week |
| `sb_skill.json`, `sb_competency.json`, `sb_scale.json`, `sb_grade.json` | same names | Skills and the 1 to 5 scale |
| `sb_skilllevel.json` | `sb_skilllevel` | Required level per role, actual level per employee, skills taught by a course |
| `sb_learningpathtemplate.json` | `sb_learningpathtemplate` | Internal catalog, level 1 (path) |
| `sb_learningcoursetemplate.json` | `sb_learningcoursetemplate` | Internal catalog, level 2 (course) |
| `sb_learningmoduletemplate.json` | `sb_learningmoduletemplate` | Internal catalog, level 3 (module) |
| `sb_learningpath.json`, `sb_learningcourse.json`, `sb_module.json` | same names | Learning history (completed, in progress, overdue) |
| `sb_certificate.json`, `sb_certificatetemplate.json`, `sb_issuingorganization.json` | same names | Certificates held and the certificate catalog |
| `sb_individualdevelopmentplantemplate.json` and `...itemtemplate.json` | same names | The baseline plan per job profile |
| `sb_developmentmethod.json`, `sb_idpobjective.json` | same names | Method and objective of a plan item |
| `sb_individualdevelopmentplan.json` and `...item.json` | same names | The output, and existing plans for cert watch |

The mock has 13 employees, 5 job profiles, 25 skills, 5 path templates, 25 course templates, 75 module templates, 25 library documents, 12 certificate templates and 50 external courses.

The output is a draft `sb_individualdevelopmentplan` with `statuscode = 1` (Draft) and plan items with `statuscode = 1` (Not started). The manager approval maps to the existing plan lifecycle: Draft, Sent For Review, Sent For Approval, Execution. The demo stops at Draft.

### Proposed extensions

These are **not** in the current schema. In the mock they are extra files or fields. For production they are proposals.

- **External catalog** (`x_external_catalog.json`, fictional providers). Options: an external flag on `sb_learningcoursetemplate`, or a connector.
- **Certificate requirements per role** (`x_certification_requirements.json`). Today there is no link between a job profile and required certificates.
- **Mentor capacity** on `contact`. Today the schema has only `sb_mentorid`. Mentor candidates are contacts with a high actual `sb_skilllevel` in the gap skill.
- **Course lookup on plan items.** A plan item has no lookup to a course template. The template ID goes into the item description. A lookup `sb_learningcoursetemplateid` on the plan item would let approval create the course assignment.
- **Time budget.** 10% of `sb_workhoursperweek`, for 13 weeks.

## Step 2. Make it production ready

### Observability

Tracing uses the Foundry SDK instrumentation (`AIProjectInstrumentor`) and Azure Monitor (Application Insights). We add our own spans on top.

| Span | What it covers | Main attributes (prefix `growthpath.`) |
|---|---|---|
| `pdp.generate` | One request (parent span) | `employee`, `parallel`, `gap_count`, `item_count`, `normalized_fields`, `validation_error_count` |
| `pdp.gap_analysis` | Agent 1 | `latency_ms`, `tokens`, `tool_call_count`, `json_retry` |
| `pdp.curation` | Agent 2 | same, plus `citation_count` |
| `pdp.mentor_match` | Agent 3 | same |
| `pdp.cert_check` | Agent 4 | same |
| `pdp.compose` | Agent 5 | same |
| `pdp.cert_watch` | Proactive flow, one per employee | `certificates`, `merged_items`, `validation_error_count` |

The guardrail adds `dropped_completed`, `dropped_over_budget`, `kept_hours` and `budget_hours` to the stage span. The trace ID is shown in the UI and the CLI output. Message content capture is on in dev and should be off in production.

![Trace in Foundry](images/trace.png)
<!-- TODO(human): screenshot of one trace in Foundry / App Insights showing pdp.generate with the five child spans and the fan-out (agents 2, 3, 4 overlap in time). -->

How the traces diagnose problems:

| Symptom | Where to look | Likely cause |
|---|---|---|
| Plan is slow | `latency_ms` per stage | One slow agent. The composer is the slowest stage in saved runs (about 12 to 27 s) |
| Plan misses items | `dropped_over_budget`, `dropped_completed` | The guardrail removed them. This is by design |
| Invented ID | `validation_error_count`, `normalized_fields` | A model wrote a wrong ID. The validator catches it |
| Stage fails | `growthpath.error` on the span, `json_retry` | Bad JSON from an agent, or a tool error |
| Cost grows | `tokens` per stage | The curator uses the most tokens (about 11,000 to 17,000 per run) because of file search |

Metrics to watch: latency per agent and end to end, tokens per agent, tool call error rate, JSON retry rate, share of items with citations, number of validation errors.

### Evaluation

**Dataset.** `growthpath/evaluation/dataset.jsonl` has 20 cases:

- 3 personas (Maya, Daniel, Sofia).
- 10 other employees from the mock directory.
- 7 edge cases: no gaps, no internal course for a skill, no mentor with capacity, expired certificate, employee given by full name, an uncompleted course, and an unknown employee (a typo).

Each row has the expected gap skills, the expected certificate actions and a list of items that must not be recommended. The expectations are derived from the data, not written by hand.

**Evaluators.**

| Kind | Evaluator | What it checks |
|---|---|---|
| Custom code | `no_invented_ids` | Every ID exists in the data |
| Custom code | `gap_coverage` | Each expected gap has at least one item |
| Custom code | `cert_coverage` | Each expiring or expired certificate has an action |
| Custom code | `within_time_budget` | Total hours fit the budget |
| Custom code | `no_completed_recommended` | The plan does not repeat a completed course |
| Custom code | `error_handled` | An unknown employee gives a clear error and no agent call |
| Built-in (Foundry) | groundedness, relevance, coherence | Quality of the text, scored by an LLM judge |
| Built-in (Foundry) | task adherence | The plan does what was asked |
| Built-in (Foundry) | tool call accuracy | The agents call the right tools with the right arguments |

Fluency and safety. The plan is short structured text, so we did not add a separate fluency score. We rely on coherence. Foundry content safety is on by default for the model deployments. The plan holds no salary, health or rating data.

![Evaluation results in Foundry](images/eval-results.png)
<!-- TODO(human): screenshot of the evaluation run in the Foundry portal (metrics table / per-row view). -->

**Results, before and after the guardrails.** Same 5 cases (3 personas, no-gaps, unknown employee). "Before" is a replay of the first fix round. "After" is a live run with the guardrails.

| Metric | Before | After |
|---|---|---|
| no_invented_ids | 1.0 | 1.0 |
| gap_coverage | 0.971 | 0.886 |
| cert_coverage | 1.0 | 1.0 |
| within_time_budget | 0.8 | 1.0 |
| no_completed_recommended | 0.8 | 0.8 |
| error_handled | 1.0 | 1.0 |
| groundedness | 4.0 | 5.0 |
| relevance | 4.75 | 5.0 |
| coherence | 5.0 | 4.75 |
| task_adherence | 1.0 | 1.0 |
| tool_call_accuracy | 2.75 | 5.0 |

How to read it:

- The first evaluation found real problems: plans that were too long (Sofia had 88 h against a 52 h budget) and a completed course that came back (`kubernetes-administration`).
- We fixed them in code, not only in prompts. After the fix, the plans fit the budget (final demo runs: Maya 48 h, Daniel 46 h, Sofia 24 h).
- Final full live run (20 cases): `no_invented_ids` 1.0, `gap_coverage` 0.935 (high-priority gaps), `gap_coverage_all` 0.868, `cert_coverage` 1.0, `within_time_budget` 0.95, `no_completed_recommended` 1.0, `error_handled` 1.0, groundedness 5.0, relevance 5.0, coherence 4.95, task adherence 1.0, tool call accuracy 5.0. Five cases are below target. One case is over the hour budget (Grace Adeyemi, 92 h). Details are in `eval-before-after.md`.
- `gap_coverage` fell. This is the cost of the hour cap. Lower priority gaps are dropped and listed as "next cycle" risks.
- `no_completed_recommended` stays at 0.8 in this 5-case table (it is 1.0 after the evaluator fix, see the final run). The remaining hit is a false alarm from the evaluator. A plan item for the `Cloud Security Path` (not completed) cites the library file of a completed course, and the evaluator matches the course ID. The path itself is not completed.
- LLM-judge scores come from single runs. They vary by about 0.25 to 1 between runs. Treat them as signals, not exact values.
- Note on the "before" budget number. It counted a path and its child courses twice. The "after" number counts each path once.

**In the development lifecycle.**

1. Developer changes a prompt, a tool or a guardrail.
2. Run `python -m growthpath.evaluation.run_eval` on the dataset. Replay mode serves saved runs and needs no Azure calls.
3. Compare the table with the last run.
4. In CI (proposed): a GitHub Action runs the custom evaluators on each pull request. It fails if a score drops below its threshold. The LLM-judge scores run nightly.
5. In production (proposed): sample real traces and run the same evaluators on them.

### Governance and reliability

| Goal | How GrowthPath does it |
|---|---|
| Consistent output | Low temperature on agents 1 to 4. Strict JSON contracts. One retry on bad JSON. A saved-run replay mode for demos |
| No invented items | `validate_idp_draft` checks every ID against the data. It also checks status codes, the 90-day window and that required template items are present |
| Code owns what code can own | `normalize_idp` sets dates, IDs and status codes. The model never decides them. It clamps item dates to the plan window and keeps existing items on update |
| Budget and repeats | `guard_learning` drops completed courses and keeps items in priority order until the hour budget is full |
| Safe behaviour | The plan is a draft. A manager approves it. Default Foundry content safety. No sensitive HR data in free text |
| Graceful failure | A failing stage does not stop the run. Its error goes to the composer. An unknown employee gives a clear error before any agent runs |
| Maintainability | Prompts and agent specs in git. Agents are versioned with `create_version`. Tools and data are separate from prompts. Mock tools can be swapped for Dataverse calls |

How knowledge and tools ground the answers:

- **Internal material** comes from file search over the vector store. Library files are named after the course template ID. So a citation resolves to a real record. The runtime records each file search call and its results (file name, score, quote) in the run output.
- **Everything else** (gaps, external courses, mentors, certificates) comes only from tool output.
- The composer has no tools. It can only use what the other agents returned.

## Step 3. The end-to-end workflow

### On-demand run

Example: Maya Chen, Backend Engineer, promotion to Senior Backend Engineer.

```mermaid
sequenceDiagram
    participant UI as UI / CLI
    participant O as Orchestrator
    participant G as 1 Gap Analyst
    participant C as 2 Curator
    participant M as 3 Mentor Matcher
    participant CG as 4 Cert Guardian
    participant P as 5 Composer
    participant T as Tools / data
    participant VS as Vector store

    UI->>O: employee, target role
    O->>O: resolve employee (error if unknown)
    O->>G: EMPLOYEE_ID, TARGET_JOB_PROFILE_ID
    G->>T: get_employee_profile, get_skill_gaps
    G-->>O: gaps JSON
    par fan-out (3 workers)
        O->>C: gaps JSON
        C->>T: find_internal_learning, search_external_catalog
        C->>VS: file_search (why this course)
        C-->>O: learning JSON + citations
    and
        O->>M: gaps JSON
        M->>T: find_mentors
        M-->>O: mentors JSON
    and
        O->>CG: gaps JSON
        CG->>T: get_employee_certificates, get_certification_requirements
        CG-->>O: certificate actions JSON
    end
    O->>O: guard_learning (drop completed, cap hours)
    O->>P: gaps, learning, guardrail report, mentors, certificates, role template, as-of date
    P-->>O: draft IDP JSON + Markdown
    O->>O: normalize_idp (dates, ids, status codes)
    O->>O: validate_idp_draft
    O-->>UI: draft plan, sources, validation result, trace ID
```

Step by step:

1. **Request.** The user picks an employee and an optional target role. The orchestrator resolves the employee. An unknown name stops the run with a message that lists valid names.
2. **Gap analysis.** Agent 1 reads the profile and compares actual levels with the required levels (scale 1 to 5). It returns prioritised gaps.
3. **Fan-out.** Agents 2, 3 and 4 run in parallel in a thread pool (maximum 3 workers). All get the gaps JSON. If there are no gaps, only the certificate guardian runs.
4. **Retrieval.** The curator uses file search for the "why this course" text and the citation. It uses tools for the skills each course teaches and for the external catalog. It prefers courses, uses a path when it covers two or more gaps, and skips what the employee completed.
5. **Guardrail.** Code drops completed items and caps the hours at the budget. It reports what it dropped.
6. **Fan-in.** The composer gets all results, the baseline template of the current job profile and the as-of date. It writes a 90-day plan with milestones, a mentor and certificate steps.
7. **Normalize and validate.** Code fixes dates, IDs and status codes. The validator checks the plan against the data.
8. **Output.** The user sees a Markdown plan, the sources, the validation result and the trace ID. A Dataverse-shaped JSON draft is saved for manager review.

In saved live runs, a full run takes about 45 to 60 seconds. The three parallel agents take as long as the slowest one (about 16 to 18 s for the curator), not the sum of the three.

![Streamlit UI, Plan tab](images/ui-plan.png)
<!-- TODO(human): screenshot of the Streamlit UI, Plan tab, for Maya (Live or Replay). -->

![Streamlit UI, Agents tab](images/ui-agents.png)
<!-- TODO(human): screenshot of the Agents tab: per-agent output, tool calls, citations, latency. -->

### Proactive flow: certificate watch

`cert_watch.py` scans all employees. A certificate is in scope if it expires in 60 days or less, or has already expired. Example: Sofia Novak. Her `cloud-security-associate` expires on 2026-12-28. Her `kubernetes-operator` expired on 2026-10-15.

```mermaid
flowchart TD
    S["Timer / CLI: scan all employees<br/>as-of date 2026-12-03"] --> F{"Certificate expires<br/>in 60 days or less,<br/>or expired?"}
    F -- no --> X[Nothing to do]
    F -- yes --> E{"Existing plan<br/>for this employee?"}
    E -- no --> FULL["Run the full on-demand pipeline"]
    E -- yes --> CG["Certification Guardian"]
    CG --> CU["Learning Curator<br/>renewal preparation material"]
    CU --> GR["guard_learning"]
    GR --> CO["PDP Composer<br/>UPDATE mode"]
    CO --> NM["normalize_idp (keeps ids and status of existing items)"]
    NM --> MG{"All existing items<br/>still present?"}
    MG -- no --> RE["Code re-inserts lost items"]
    MG -- yes --> VA
    RE --> VA["validate_idp_draft"]
    VA --> SV["Save updated draft<br/>for manager review"]
    FULL --> SV
```

The composer has a second mode (UPDATE). It gets the old plan. It keeps every existing item unchanged and adds or updates only the certificate renewal items. This is one more input mode, not a new agent. Code guarantees the rule: if the composer drops an old item, code puts it back and records a warning.

In production this runs as a timer job (Azure Container Apps job or Azure Functions). In the demo it is a CLI command and a button in the UI.

### Foundry portal workflow

We also created a workflow agent in the Foundry portal: `growthpath-idp-workflow`. It shows the five agents in sequence.

![Portal workflow canvas](images/portal-workflow.png)
<!-- TODO(human): screenshot of the workflow canvas of growthpath-idp-workflow in the Foundry portal (5 agent nodes then End). -->

Limit. The agents use **local** function tools. A server-side workflow cannot run local code. In a test run, the workflow stopped after the first agent returned its tool calls. Nobody returned the tool results. So the portal workflow shows the **orchestration design only**. The real runtime is the Python orchestrator. It runs the tools locally and does the parallel fan-out.

To run the workflow fully in the portal, the tools must move to the server side. For example, they can become MCP tools or Azure Functions behind an OpenAPI tool.

### Deploy, monitor, evaluate, improve

| Stage | What happens |
|---|---|
| Deploy | `python -m growthpath.agents` creates a new version of each agent. Prompts come from git. The knowledge script refreshes the vector store from the library files |
| Run | UI or CLI calls the orchestrator. Cert watch runs on a timer |
| Monitor | Traces and metrics in Application Insights. Alerts on validation errors, JSON retries and latency (proposed) |
| Evaluate | Dataset with custom and built-in evaluators. Gate on each pull request (proposed). Sampled production traces (proposed) |
| Improve | Read the trace and the failing case. Fix the cause. Prefer a code guardrail when a rule must always hold. Change a prompt otherwise. Re-run the evaluation. Compare before and after. Manager edits and rejections become new test cases |

## Impact

Only a dev environment is available. So there are no production numbers. This section separates **measured** numbers from **assumptions**.

### Measured

| Measure | Value | Source |
|---|---|---|
| Invented IDs in plans | 0 in all evaluated cases | `no_invented_ids` = 1.0 |
| Certificates with an action | 100% | `cert_coverage` = 1.0 |
| High-priority gap coverage | 0.94 over 20 cases (0.87 over all gaps) | `gap_coverage`, `gap_coverage_all` |
| Plans within the time budget | 95% (19 of 20) | `within_time_budget` = 0.95 (final full run) |
| Groundedness / relevance (LLM judge, 1 to 5) | 5.0 / 5.0 | Foundry evaluation, final full run (20 cases) |
| Tool call accuracy (1 to 5) | 2.75 before, 5.0 after (5.0 on 20 cases) | Foundry evaluation |
| Plan hours vs the 52 h budget | Sofia 88 h before, 24 h after. Final demo runs: Maya 48 h, Daniel 46 h, Sofia 24 h | Evaluation notes, saved runs |
| Time to produce a plan | About 45 to 60 s end to end | Saved live runs (traces) |
| Learning items with a citation | Every internal item cites a library file | Curator output and file search records |

### Assumption (clearly not measured)

These numbers are estimates. The author can replace them with real figures.

**Manager and L&D time per plan.**

- Assumption: a manager spends 2 to 3 hours to prepare a good plan by hand. This covers skill comparison, catalog search, mentor search and writing.
- Assumption: L&D spends 0.5 to 1 hour per plan on checks and catalog advice.
- Assumption: with GrowthPath, the manager spends 20 to 40 minutes to review and edit a draft. L&D time falls to about 10 minutes.
- Reasoning: the agents do the search and the first draft. People still read and decide. We keep the review time high on purpose, because the plan must be right.
- Result: about 70 to 85% less time per plan. For a company with 200 employees and one plan per year, this saves roughly 350 to 600 hours per year.

**Lapsed certificates.**

- Assumption: with manual tracking, 10 to 20% of certificate renewals are late or missed.
- Assumption: a 60-day proactive window with an automatic plan update cuts this to 2 to 5%.
- Reasoning: the main cause of a lapse is that nobody sees the date. The watch removes that cause. It does not remove all lapses, because people can still skip the course.

**Quality.**

- Assumption: plans become more consistent, because every plan uses the same competency data, the same catalog and the same rules.
- Qualitative effect: employees see a plan that fits their level and time. Managers get a starting point instead of a blank page. L&D sees more use of the internal catalog.

## Limits and next steps

**Limits**

- All data is mock data. No real HR system or LMS is connected.
- There is no authentication, no multi-tenancy and no enrolment in courses.
- LLM-judge scores come from single runs and vary. The before and after comparison uses 5 cases. A final full run covers all 20 cases.
- `gap_coverage` is lower after the hour cap. The cap trades coverage for a realistic plan. Dropped gaps need a "next cycle" view.
- The portal workflow shows the design only (see above).
- In the final full run, `no_completed_recommended` is 1.0. The earlier Sofia false alarm was fixed in the evaluator.
- Agents 1 to 4 use `gpt-4.1-mini` and the composer uses `gpt-oss-120b`. This fits the trial quota. A production model choice needs a cost and quality test.

**Next steps**

1. Run the full 20-case dataset and add repeated runs to measure variance.
2. Add the evaluators to a CI gate and to sampled production traces.
3. Replace the mock tools with Dataverse Web API calls. Add the proposed schema extensions.
4. Move the tools to the server side (MCP or Azure Functions) so the portal workflow runs end to end.
5. Link plan approval to the existing approval flow (Draft to Sent For Approval) and create course assignments on approval.
6. Run the certificate watch as a timer job and send notifications.
7. Replace the assumptions in the Impact section with real numbers from a pilot.

## How the course concepts shaped this

| Course concept | What changed in GrowthPath |
|---|---|
| Specialised agents with clear roles | One prompt became five small agents. Each has its own tools. This made each one testable |
| Orchestration patterns | We chose a Python orchestrator with fan-out and fan-in. It is faster and easier to trace than an orchestrator agent that calls agents as tools. The portal workflow stays as a design view |
| Grounding with knowledge and tools | File search with citations for internal material. Tool output for everything else. The composer has no tools |
| Observability | Custom spans per stage and attributes made the slow agent and the failing stage visible. The duplicate tool call was found this way |
| Evaluation | A dataset, custom evaluators and built-in evaluators. The first run found a long plan and a repeated course. The second run proved the fix |
| Governance and reliability | The model proposes. Code decides. Code owns dates, IDs and status codes, and it checks every ID. A human approves the draft |
| Lifecycle | Prompts in git, agent versions, replay mode, an evaluation gate in the proposed CI |

The main lesson: a prototype can look good in a demo and still invent an ID or ignore a time budget. The move to production readiness was mostly about measurement and about moving fixed rules out of prompts and into code.
