<!-- TODO(author): confirm sb_* names may be shown, else alias -->
# GrowthPath: multi-agent Personal Development Plans

Microsoft Agent-a-Thon, Level 3 (Architect). Final activity: design and deliver a multi-agent solution.

All people, companies and data are fictional (company: Contoso). The data is mock data.

## Summary

GrowthPath builds and maintains a 90-day Personal Development Plan for an employee. In the data model this is the Individual Development Plan (IDP). Both names mean the same plan.

Five specialised agents do the work. A Python orchestrator runs them, in parallel where possible. Code guardrails check every result. The plan is always a **draft**. A manager approves it.

Key results (final live run, 20 cases):

- 0 invented IDs. Every course, mentor and certificate exists in the data.
- Every expiring or expired certificate has an action.
- Gaps with high priority: 93.5% covered by at least one item.
- Groundedness 5.0, relevance 5.0, tool call accuracy 5.0 (scale 1 to 5).
- 19 of 20 plans fit the time budget. The miss was found, explained and fixed (see Evaluation).

## Step 1. Design the solution

### Business problem

An HRM system the author works with has recruiting, people management and learning modules. Development plans are still manual:

- A manager compares skills with the role, searches the course library, finds a mentor and checks certificates.
- L&D keeps the catalog and the plans in sync.
- Certificates expire and nobody warns the employee in time.
- Plans go stale after the first quarter.

The result: slow plans, weak plans and lapsed certificates.

### Intended users

| User | Needs | GrowthPath gives |
|---|---|---|
| Employee | A clear plan with realistic hours | 90-day plan: courses, mentor, certificate steps |
| Manager | A fast draft to review | A draft with reasons and citations, not a blank page |
| L&D specialist | Plans that use the internal catalog | Internal material first. External courses only for catalog gaps |

### The agents

Agents 1 to 4 run on `gpt-4.1-mini` (temperature 0.2). The composer runs on `gpt-oss-120b`. The trial quota is limited and `o4-mini`, the first choice, is deprecated. The composer only writes from given input and has no tools, so it does not need strong tool calling.

| # | Agent | Responsibility | Tools and knowledge |
|---|---|---|---|
| 1 | `skills-gap-analyst` | Compare employee skills with the current or target role. Output prioritised gaps | `get_employee_profile`, `get_skill_gaps` |
| 2 | `learning-curator` | Pick internal courses or paths for each gap. Add external courses only if internal material is missing. Respect learning history | File search over vector store `contoso-learning-library`; `find_internal_learning`, `search_external_catalog` |
| 3 | `mentor-matcher` | Pick 1 or 2 mentors with a higher skill level and free capacity | `find_mentors` |
| 4 | `certification-guardian` | Check certificates (valid, expiring within 60 days, expired). Check what the target role requires. Propose renew or obtain actions | `get_employee_certificates`, `get_certification_requirements` |
| 5 | `pdp-composer` | Merge outputs 1 to 4 into a 90-day plan. Never invent items | None. Input only |

The function tools run locally and read the mock data. Each agent sees only its own tools. Agents get their input as labelled text blocks (for example `GAPS_JSON`). Prompts are in git.

### Why multi-agent beats one agent

| Question | One big agent | Five specialised agents |
|---|---|---|
| Focus | One long prompt, many rules | Short prompts, one rule set each |
| Tools | Sees all tools, picks the wrong one | Sees only its own tools |
| Speed | All steps in sequence | Agents 2, 3, 4 run in parallel |
| Testing | Only the final plan | Each agent and stage |
| Diagnosis | "The plan is bad" | The trace shows the failing agent |
| Change | A prompt change can break everything | Change and test one agent |

Real example: the per-agent tool call score showed that the gap analyst called a tool twice (score 2.75). We removed the extra tool from that agent. The score went to 5.0. A single agent would hide this.

### Orchestration decision

We compared three designs: a sequential portal workflow, an orchestrator agent that calls agents as tools, and a Python orchestrator with fan-out and fan-in. We chose the third. It is deterministic, easy to evaluate and trace, and it runs agents 2, 3, 4 in parallel. It also allows the proactive certificate watch. The portal workflow is kept as a design view.

### Information flow

```mermaid
flowchart LR
    U["Request<br/>employee, optional target role"] --> G["1 Skills Gap Analyst"]
    G -- gaps JSON --> C["2 Learning Curator<br/>(file search + tools)"]
    G -- gaps JSON --> M["3 Mentor Matcher"]
    G -- gaps JSON --> CG["4 Certification Guardian"]
    C -- learning JSON --> GR{{"guard_learning<br/>drop completed, cap hours"}}
    GR --> P["5 PDP Composer"]
    M -- mentors JSON --> P
    CG -- certificate actions JSON --> P
    G -- gaps JSON --> P
    P --> N["normalize_idp<br/>code owns dates, ids, status"]
    N --> V["validate_idp_draft"]
    V --> O["Draft IDP: JSON + Markdown<br/>manager approval"]
    D[("Mock Dataverse data<br/>+ vector store")] -.-> G
    D -.-> C
    D -.-> M
    D -.-> CG
```

Agents talk only through JSON. The runtime parses each answer. If the JSON is bad, it retries once. If it fails again, that stage fails with a clear error. The composer receives the stage errors and writes a partial plan.

## Dataverse mapping and proposed extensions

The mock data uses the logical names of the real data contract. Later, the mock tools can be swapped for Dataverse Web API calls. The agents do not change.

| Area | Mock files and tables |
|---|---|
| People and roles | `contact`, `sb_jobprofile` |
| Skills and levels | `sb_skill`, `sb_competency`, `sb_scale`, `sb_grade`, `sb_skilllevel` (required level per role, actual level per employee, skills taught by a course) |
| Learning catalog and history | `sb_learningpathtemplate`, `sb_learningcoursetemplate`, `sb_learningmoduletemplate`; history in `sb_learningpath`, `sb_learningcourse`, `sb_module` |
| Certificates | `sb_certificate`, `sb_certificatetemplate`, `sb_issuingorganization` |
| Plans | `sb_individualdevelopmentplan` and its items; plan templates per role (`sb_individualdevelopmentplantemplate` and item templates); `sb_developmentmethod`, `sb_idpobjective` |

The output is a draft plan with status Draft and items with status Not started. Manager approval maps to the existing lifecycle: Draft, Sent For Review, Sent For Approval, Execution. The demo stops at Draft.

**Proposed extensions** (not in the current schema; mocked in this repo):

- External course catalog. Options: an external flag on the course template, or a connector.
- Required certificates per job profile. No such link exists today.
- Mentor capacity on the employee record. Today there is only a mentor lookup.
- A course lookup on plan items, so approval can create the course assignment.
- Learning time budget: 10% of weekly work hours for 13 weeks. We chose 10% as a common planning rule. It is a single setting.

## Step 2. Make it production ready

### Observability

We use the Foundry SDK instrumentation and Azure Monitor (Application Insights). We add our own spans.

| Span | Covers | Main attributes (prefix `growthpath.`) |
|---|---|---|
| `pdp.generate` | One request (parent) | `employee`, `parallel`, `gap_count`, `item_count`, `normalized_fields`, `validation_error_count` |
| `pdp.gap_analysis`, `pdp.curation`, `pdp.mentor_match`, `pdp.cert_check`, `pdp.compose` | One agent each | `latency_ms`, `tokens`, `tool_call_count`, `json_retry`, `citation_count`, `error` |
| `pdp.compose` (extra) | Guardrail report | `dropped_completed`, `dropped_over_budget`, `kept_hours`, `budget_hours` |
| `pdp.cert_watch` | Proactive flow, per employee | `certificates`, `merged_items`, `validation_error_count` |

A post-compose `budget-check` records plans that exceed the budget without a guard flag. The trace ID is shown in the UI and the CLI. Message capture is on in dev and should be off in production.

<!-- SCREENSHOT(author): Foundry or App Insights trace of one live run: pdp.generate with five child spans; agents 2, 3, 4 must overlap in time. Hide endpoint and subscription. Save as submission/images/trace.png -->
![Trace in Foundry](images/trace.png)

*Screenshot pending: trace of one live run with five child spans.*

How the data diagnoses problems:

| Symptom | Where to look | Likely cause |
|---|---|---|
| Slow plan | `latency_ms` per stage | One slow agent. In saved runs the composer is slowest (12 to 27 s) |
| Items missing | `dropped_over_budget`, `dropped_completed` | Guardrail removed them (by design) |
| Invented ID | `validation_error_count`, `normalized_fields` | The model wrote a wrong ID. The validator caught it |
| Stage fails | `error`, `json_retry` | Bad JSON or a tool error |
| Plan over budget | `budget-check` error | Guard kept items over budget to cover a high-priority gap |
| Cost rises | `tokens` | The curator uses most tokens (11,000 to 17,000 per run, file search) |

Suggested alert thresholds (proposed): JSON retry rate above 5%, any `validation_error_count` above 0, composer latency above 30 s, tool error rate above 2%.

### Evaluation

**Dataset.** `growthpath/evaluation/dataset.jsonl` has 20 cases: 3 personas, 10 other employees, and 7 edge cases (no gaps, no internal course, no mentor capacity, expired certificate, full name instead of slug, uncompleted course, unknown employee). Expected gaps, certificate actions and "must not recommend" lists are derived from the data, not written by hand.

| Kind | Evaluator | Checks |
|---|---|---|
| Code | `no_invented_ids` | Every ID exists in the data |
| Code | `gap_coverage` | Every high-priority gap has an item (`gap_coverage_all` covers all gaps) |
| Code | `cert_coverage` | Every expiring or expired certificate has an action |
| Code | `within_time_budget` | Hours fit the budget |
| Code | `no_completed_recommended` | No completed course is repeated |
| Code | `error_handled` | Unknown employee gives a clear error, no agent call |
| Foundry | groundedness, relevance, coherence | Text quality, LLM judge |
| Foundry | task adherence, tool call accuracy | Does the task; right tools, right arguments |

Fluency is covered by coherence. Safety: Foundry content safety is on for the deployments, and plans hold no salary, health or rating data.

<!-- SCREENSHOT(author): Foundry portal, the evaluation run (metrics table and per-row view). Save as submission/images/eval-results.png -->
![Evaluation results in Foundry](images/eval-results.png)

*Screenshot pending: Foundry evaluation run, metrics table and per-row view.*

**Before and after the guardrails** (same 5 cases: 3 personas, no-gaps, unknown employee):

| Metric | Before | After |
|---|---|---|
| no_invented_ids | 1.0 | 1.0 |
| gap_coverage (high-priority gaps) | n/a | 0.91 |
| gap_coverage_all | 0.971 | 0.886 |
| cert_coverage | 1.0 | 1.0 |
| within_time_budget | 0.8 | 1.0 |
| no_completed_recommended | 0.8 | 1.0 |
| error_handled | 1.0 | 1.0 |
| groundedness | 4.0 | 5.0 |
| relevance | 4.75 | 5.0 |
| coherence | 5.0 | 4.75 |
| task_adherence | 1.0 | 1.0 |
| tool_call_accuracy | 2.75 | 5.0 |

The first run found real problems: Sofia's plan had 88 h against a 52 h budget, and a completed course came back. We fixed both in code and removed the gap analyst's duplicate tool. The cost is lower `gap_coverage_all`: the hour cap drops low-priority gaps and lists them as risks. Judge scores come from single runs and vary by 0.25 to 1.

**Final run, all 20 cases (live):** no_invented_ids 1.0, gap_coverage 0.935 (all gaps 0.868), cert_coverage 1.0, within_time_budget 0.95 (mean plan 29.1 h of 52 h), no_completed_recommended 1.0, error_handled 1.0, groundedness 5.0, relevance 5.0, coherence 4.95, task adherence 1.0, tool call accuracy 5.0.

**One more iteration (evals found, cause, guardrail, re-run).**

1. The final run found one budget miss: Grace had a 92 h plan against 52 h.
2. Root cause: Grace has five high-priority gaps. The guard keeps the shortest item for every high-priority gap even over budget, because coverage wins. The curator offered long paths (36 h and 48 h).
3. Fix: the guard now respects the remaining budget. A post-compose `budget-check` flags any plan over budget. The certificate watch uses the remaining budget too. An agent answer with only an error is now a stage error.
4. Re-run of the affected cases: Grace 36 h (an earlier on-demand run 50 h), Sofia 24 h, within_time_budget 1.0.

The guard may still exceed the budget to cover a high-priority gap. The plan then states this as a risk. Only 2 of 20 cases were re-run after the fix.

**In the development lifecycle.**

1. Change a prompt, a tool or a guardrail.
2. Run `python -m growthpath.evaluation.run_eval` (use `--replay` for saved runs, no Azure calls).
3. Compare with the last run.
4. **Implemented:** a GitHub Action (`growthpath-eval.yml`) runs on every pull request. It runs the unit tests, then a replay gate on the 3 persona fixtures with no Azure calls. It fails if `no_invented_ids` is below 1.0 or `gap_coverage` is below 0.8.
5. **Proposed:** a nightly run of the LLM-judge evaluators, gates for the other metrics, and evaluation of sampled production traces.

### Governance and reliability

| Goal | How |
|---|---|
| Consistent output | Low temperature on agents 1 to 4. Strict JSON contracts. One retry. Replay mode for demos |
| No invented items | `validate_idp_draft` checks every ID, status code, the 90-day window and required template items |
| Code owns what code can own | `normalize_idp` sets dates, IDs and status codes. Item dates are clamped to the plan window. Existing items keep their status on update |
| No repeats, budget | `guard_learning` drops completed courses and fills the hour budget in priority order |
| Safe behaviour | Draft plan, human approval, content safety, no sensitive HR data |
| Graceful failure | A failing stage does not stop the run. Its error goes to the composer. An unknown employee fails before any agent runs |
| Maintainability | Prompts and specs in git. Agent versions with `create_version`. Tools and data are separate from prompts |

Grounding: internal material comes from file search. Library files are named after the course template ID, so a citation resolves to a real record. The runtime records each file search call (file, score, quote). Gaps, external courses, mentors and certificates come only from tool output. The composer has no tools.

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
        C->>VS: file_search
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
    O->>O: validate_idp_draft + budget-check
    O-->>UI: plan, sources, validation result, trace ID
```

Steps:

1. **Request.** The user picks an employee and an optional target role. An unknown name stops the run and lists valid names.
2. **Gap analysis.** Agent 1 compares actual and required levels (scale 1 to 5) and returns prioritised gaps.
3. **Fan-out.** Agents 2, 3, 4 run in parallel (maximum 3 workers). With no gaps, only the guardian runs.
4. **Retrieval.** The curator uses file search for the "why this course" text and the citation. Tools give the skills each course teaches and the external catalog. It prefers courses, uses a path when it covers two or more gaps, and skips completed work.
5. **Guardrail.** Code drops completed items and caps hours.
6. **Fan-in.** The composer gets all results, the role's baseline template and the as-of date.
7. **Normalize and validate.** Code fixes dates, IDs, status codes. The validator checks the plan against the data.
8. **Output.** Markdown plan, sources, validation result, trace ID. A Dataverse-shaped JSON draft is saved for review.

In saved live runs a full run takes about 45 to 60 s. The three parallel agents take as long as the slowest one, not the sum.

**Output excerpt** (Maya, saved live run, shortened):

```text
Individual Development Plan - Maya Chen (target: Senior Backend Engineer)
3  Observability with OpenTelemetry         Internal course   2026-12-03 to 2026-12-24  10 h
4  Backend Architecture Path                Learning path     2026-12-25 to 2027-02-26  36 h
5  Mentoring with Omar Haddad               Mentoring         2027-02-27 to 2027-03-03
6  Enroll in System Design Professional     Certification     2027-02-27 to 2027-03-03
Learning budget: 46 h used of 52 h.
Open risks: no dedicated items for system-design, api-design, code-review and communication
            (budget cap); listed as next-cycle items.
```

<!-- SCREENSHOT(author): Streamlit UI, Plan tab, for Maya Chen with Generate IDP done. Save as submission/images/ui-plan.png -->
![Streamlit UI, Plan tab](images/ui-plan.png)

*Screenshot pending: Streamlit UI, Plan tab for Maya Chen.*

<!-- SCREENSHOT(author): Streamlit UI, Agents tab: per-agent output, tool calls, citations, latency. Save as submission/images/ui-agents.png -->
![Streamlit UI, Agents tab](images/ui-agents.png)

*Screenshot pending: Streamlit UI, Agents tab.*

### Proactive flow: certificate watch

`cert_watch.py` scans all employees. A certificate is in scope if it expires within 60 days or is already expired. We chose 60 days to leave time for a course and an exam. Example: Sofia Novak. Her Cloud Security Associate expires on 2026-12-28. Her Kubernetes Operator expired on 2026-10-15.

```mermaid
flowchart TD
    S["Timer / CLI: scan all employees<br/>as-of date 2026-12-03"] --> F{"Expires within 60 days<br/>or expired?"}
    F -- no --> X[Nothing to do]
    F -- yes --> E{"Existing plan?"}
    E -- no --> FULL["Full on-demand pipeline"]
    E -- yes --> CG["Certification Guardian"]
    CG --> CU["Learning Curator<br/>renewal preparation"]
    CU --> GR["guard_learning<br/>(remaining budget)"]
    GR --> CO["PDP Composer, UPDATE mode"]
    CO --> NM["normalize_idp<br/>keeps ids and status of existing items"]
    NM --> MG{"All old items present?"}
    MG -- no --> RE["Code re-inserts lost items"]
    MG -- yes --> VA
    RE --> VA["validate_idp_draft"]
    VA --> SV["Save updated draft for review"]
    FULL --> SV
```

UPDATE is a second input mode of the composer, not a new agent. It keeps every old item and adds or updates only renewal items. Code guarantees this: if the composer drops an old item, code restores it and records a warning. In production this runs on a timer (Azure Container Apps job or Azure Functions). In the demo it is a CLI command and a UI button.

### Foundry portal workflow

The workflow agent `growthpath-idp-workflow` shows the five agents in sequence.

<!-- SCREENSHOT(author): Foundry portal, Build > Agents, workflow growthpath-idp-workflow canvas: 5 agent nodes then End. Save as submission/images/portal-workflow.png -->
![Portal workflow canvas](images/portal-workflow.png)

*Screenshot pending: Foundry portal workflow canvas.*

Limit: the agents use local function tools, and a server-side workflow cannot run local code. In a test the run stopped after the first agent returned its tool calls. So the portal workflow shows the orchestration design only. The real runtime is the Python orchestrator. To run it fully in the portal, move the tools to the server side (MCP or Azure Functions).

### Deploy, monitor, evaluate, improve

| Stage | What happens |
|---|---|
| Deploy | `python -m growthpath.agents` creates new agent versions from git prompts. A script refreshes the vector store |
| Monitor | Traces and metrics in Application Insights. Alerts on the thresholds above |
| Evaluate | Dataset with code and Foundry evaluators. PR gate (implemented). Nightly judge run and sampled production traces (proposed) |
| Improve | Read the trace, find the cause, fix it. Use a code guardrail when a rule must always hold, a prompt change otherwise. Re-run and compare. Manager edits become new test cases |

## Impact

Only a dev environment exists, so there are no production numbers. Measured values and assumptions are kept apart.

**Measured** (details in Evaluation):

- 0 invented IDs; 100% certificate coverage; 93.5% high-priority gap coverage (20 cases).
- 19 of 20 plans within budget in the final run; the miss was fixed and re-run at 36 h.
- Mean plan 29.1 h against a 52 h budget. Sofia fell from 88 h to 24 h.
- A plan takes about 45 to 60 s end to end. Every internal item cites a library file.

**Assumptions** (not measured; replace with pilot data):

| Effect | Assumption | Reasoning |
|---|---|---|
| Manager time per plan | 2 to 3 h by hand, 20 to 40 min to review a draft: 70 to 85% less | Agents do the search and first draft. People still read and decide, so review time stays high |
| L&D time per plan | 30 to 60 min before, about 10 min after | L&D mostly checks catalog fit. Citations make this check fast |
| Time saved, 200 employees, 1 plan a year | About 350 to 600 h a year | Arithmetic on the two rows above only |
| Lapsed certificates | 10 to 20% late or missed by hand; 2 to 5% with the watch | The main cause of a lapse is that nobody sees the date. The watch removes that cause but cannot force people to study |

Qualitative effect: plans fit the person's level and time, and follow the same rules for everyone.

## Limits and next steps

**Limits**

- Mock data only. No real HRM, LMS, authentication or course enrolment.
- The plan is a draft. The 52 h cap trades gap coverage for a realistic plan, and the guard may still exceed it to cover a high-priority gap.
- After the final fix only 2 of 20 cases were re-run. Judge scores vary between runs.
- The CI gate covers 3 cases and 2 metrics. The portal workflow shows the design only.
- Model choice follows the trial quota. A production choice needs a cost and quality test.

**Next steps**

1. Re-run all 20 cases after the budget fix and repeat runs to measure variance.
2. Replace mock tools with Dataverse calls; move tools server-side so the portal workflow runs.
3. Link approval to the existing approval flow and create course assignments.
4. Run the certificate watch on a timer, add notifications, and replace assumptions with pilot numbers.

## How the course concepts shaped this

| Concept | What changed |
|---|---|
| Specialised agents | One prompt became five small agents with their own tools. Each is testable |
| Orchestration patterns | Python fan-out and fan-in, chosen for speed and traceability. The portal workflow stays as a design view |
| Grounding | File search with citations for internal material. Tool output for the rest. A composer with no tools |
| Observability | Custom spans and attributes showed the slow agent, the duplicate tool call and the budget miss |
| Evaluation | Dataset plus code and Foundry evaluators found a long plan, a repeated course and a budget miss. Re-runs proved the fixes. A PR gate keeps them fixed |
| Governance | The model proposes, code decides. A human approves |

Main lesson: a prototype can demo well and still invent an ID or ignore a budget. The move to production readiness was mostly measuring, then moving fixed rules from prompts into code.
