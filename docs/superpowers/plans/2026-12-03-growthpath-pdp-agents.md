# GrowthPath Multi-agent IDP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a five-agent Foundry system. It drafts a Dataverse-shaped Individual Development Plan (IDP) from mock HRM data, internal learning (RAG), an external catalog, mentors and certificates. The system has tracing, evaluation, a proactive certificate watch, a portal workflow and a thin UI.

**Architecture:** The Python orchestrator in `growthpath/` runs: Skills Gap Analyst, then Learning Curator, Mentor Matcher and Certification Guardian in parallel, then PDP Composer. The function tools run locally over JSON files that copy the Dataverse contract of `C:\Work\hcmlms`. Internal course text sits in a Foundry vector store. Every run is saved for replay. OpenTelemetry sends spans to App Insights.

**Tech Stack:** Python 3.12 (repo `.venv`), `azure-ai-projects` 2.11 (`PromptAgentDefinition`, `FunctionTool`, `FileSearchTool`, `WorkflowAgentDefinition`), `openai` Responses API, `azure-ai-evaluation`, `azure-monitor-opentelemetry`, pytest, Streamlit.

**Spec:** `docs/superpowers/specs/2026-12-03-growthpath-pdp-agents-design.md`

## Global Constraints

- `C:\Work\hcmlms` is **read-only**. Nothing is written there. All data is mocked in `growthpath/data/`.
- Mock tables use the Dataverse logical names: `sb_*` fields; lookups are `{"id": "<guid>", "logicalname": "<table>", "name": "<display>"}`; option sets are integers.
- Mock **extensions** (not in Dataverse): field names start with `x_`, file names start with `x_`.
- IDs: `make_id(table, slug) = str(uuid.uuid5(NAMESPACE, f"{table}:{slug}"))` with `NAMESPACE = uuid.UUID("6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f")`.
- `AS_OF_DATE = date(2026, 12, 3)`. Expiring = expires in 0–60 days after AS_OF_DATE. Expired = before AS_OF_DATE. PDP horizon = 90 days.
- Learning time budget = 10% of `sb_workhoursperweek` (default 40 → 4 h/week).
- Status codes, from `hcmlms` `Entity.xml`:
  - IDP `statuscode`: 1 Draft, 108550000 Sent For Review, 108550001 Sent For Approval, 108550002 Execution, 2 Completed, 108550003 Canceled.
  - IDP item `statuscode`: 1 Not started, 108550001 On track, 2 Completed, 108550000 Canceled.
  - `sb_learningpath` / `sb_learningcourse` / `sb_module` `statuscode`: 108550000 In Progress, 108550001 Assigned, 108550005 Completed, 108550002 Uncompleted.
  - `sb_certificate` `statuscode`: 1 Active, 2 Inactive.
- Proficiency scale: one `sb_scale` "Proficiency 1-5", `sb_grade.sb_value` 1..5. A missing actual level = 0.
- Fictional only: company Contoso; external providers Northwind Academy, Fabrikam Learning, Tailspin Skills; certificate issuers Contoso Cloud Institute, Woodgrove Certification Board.
- Agent names in Foundry: `skills-gap-analyst`, `learning-curator`, `mentor-matcher`, `certification-guardian`, `pdp-composer`. Vector store: `contoso-learning-library`.
- Environment: `growthpath/.env` has `PROJECT_CONNECTION_STRING`, `MODEL_DEPLOYMENT_NAME`, `APPLICATIONINSIGHTS_CONNECTION_STRING`, `AZURE_EXPERIMENTAL_ENABLE_GENAI_TRACING`, `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT`. Copy these values from `factory/.env`. The file is git-ignored.
- Commits go to branch `growthpath`, not to `main`. Do not commit `factory/challenge-1-build/agents.py` (an unrelated local change).
- Run tests from repo root: `.venv/Scripts/python -m pytest growthpath/tests -q`.

### Demo facts (data and tests both depend on these, so do not change them)

| Persona slug | Name | Job profile → target | Must be true in data |
|---|---|---|---|
| `maya-chen` | Maya Chen | `middle-backend-engineer` → `senior-backend-engineer` | ≥ 3 gaps; `system-design` actual 2, required 4; course `python-advanced` Completed; course `distributed-systems-fundamentals` In Progress 40% |
| `daniel-okafor` | Daniel Okafor | `qa-engineer` → `data-engineer` | gaps include `sql` 2→4, `data-modeling` 1→3, `etl-pipelines` 0→3; **no internal course** teaches `etl-pipelines`; path `data-engineering-path` teaches `sql` and `data-modeling` |
| `sofia-novak` | Sofia Novak | `devops-engineer`, no target | cert `cloud-security-associate` expires 2026-12-28; cert `kubernetes-operator` expired 2026-10-15; `x_certification_requirements` for `devops-engineer` lists both templates |

Mentors: ≥ 2 contacts with actual `system-design` ≥ 4 and `x_mentorcapacity` ≥ 1. Contact `liam-park` has actual `system-design` 5 and `x_mentorcapacity` 0. The external catalog has ≥ 1 course each for `system-design`, `sql`, `data-modeling`, `etl-pipelines`.

## Review Focus

1. **Unknown employee reference** (typo in slug or name): the CLI and UI show "employee not found" plus a list of valid slugs, without calling any agent. Test: Task 5 `test_resolve_contact_unknown`.
2. **Agent returns invalid or partial JSON**: retry once, then the stage fails with the stage name in the error. The UI shows the error and the other stages still render. Test: Task 4 `test_run_agent_retries_once_then_raises`.
3. **Agent cites an ID that is not in the data** (hallucinated course, mentor or cert): the validator lists it, and the draft is marked invalid. It must never be shown as a valid plan. Test: Task 4 `test_find_unknown_ids`.
4. **Employee with no gaps** (already at target level): the plan contains only the required template items and certificate actions. Curator and Mentor are skipped. Test: Task 8 `test_generate_skips_specialists_when_no_gaps`.
5. **Replay asked for an employee who has no saved run**: a clear error that tells the user to run Live first. No silent live call. Test: Task 9 `test_replay_missing_run`.

---

## Execution waves (parallelism)

| Wave | Tasks | Who |
|---|---|---|
| PoC-0 | 1 | main session |
| PoC-1 (parallel) | 2, 3, 4 | fast sub-agents (sonnet) |
| PoC-2 (parallel) | 5, 6 | fast sub-agents |
| PoC-3 | 7, 8 (agents 1, 2, 5, sequential) → smoke run | main session |
| Week-1 (parallel) | 9, 10, 11, 12 | sub-agents |
| Week-2 (parallel) | 13, 14 | sub-agents |
| Week-3 | 15 (submission) | main + sub-agent drafts |

---

### Task 1: Scaffold, config and IDs

**Files:**
- Create: `growthpath/__init__.py`, `growthpath/config.py`, `growthpath/ids.py`, `growthpath/requirements.txt`, `growthpath/tests/__init__.py`, `growthpath/tests/test_ids.py`, `growthpath/.gitignore` (`output/`, `.state.json`), `growthpath/.env` (copied, not committed)

**Interfaces:**
- Produces: `config.AS_OF_DATE: date`, `config.DATA_DIR`, `config.LIBRARY_DIR`, `config.OUTPUT_DIR: Path`, `config.EXPIRY_WINDOW_DAYS = 60`, `config.HORIZON_DAYS = 90`, `config.BUDGET_SHARE = 0.10`, `config.settings() -> dict` (env values, loads `growthpath/.env`); `ids.make_id(table: str, slug: str) -> str`; `ids.lookup(table: str, slug: str, name: str) -> dict`; `ids.GUID_RE: re.Pattern`

- [ ] **Step 1: Write failing tests** `test_make_id_is_deterministic` (same input → same GUID; `GUID_RE.fullmatch` true), `test_make_id_differs_by_table` (`make_id("contact","x") != make_id("sb_skill","x")`), `test_lookup_shape` (keys exactly `id`, `logicalname`, `name`).
- [ ] **Step 2:** `git checkout -b growthpath`, then `pip install -r growthpath/requirements.txt` (`-r ../requirements.txt`, `pytest`, `streamlit`). Run tests → FAIL (import error).
- [ ] **Step 3:** Implement `config.py` and `ids.py` with the values from Global Constraints. Copy the 5 env variables from `factory/.env` to `growthpath/.env`.
- [ ] **Step 4:** Run tests → PASS.
- [ ] **Step 5:** Commit `feat(growthpath): scaffold config and deterministic ids`.

### Task 2: Mock data generator (Dataverse contract)

**Files:**
- Create: `growthpath/mockdata/build.py` (writes all `growthpath/data/*.json`), `growthpath/data/*.json` (generated, committed), `growthpath/tests/test_data_integrity.py`

**Interfaces:**
- Consumes: `ids.make_id`, `ids.lookup`, `config`
- Produces: one JSON list per table, with the file names from spec §5.5: `contact.json`, `sb_jobprofile.json`, `sb_competency.json`, `sb_skill.json`, `sb_scale.json`, `sb_grade.json`, `sb_skilllevel.json`, `sb_learningpathtemplate.json`, `sb_learningcoursetemplate.json`, `sb_learningmoduletemplate.json`, `sb_learningpath.json`, `sb_learningcourse.json`, `sb_module.json`, `sb_certificate.json`, `sb_certificatetemplate.json`, `sb_issuingorganization.json`, `sb_developmentmethod.json`, `sb_idpobjective.json`, `sb_individualdevelopmentplantemplate.json`, `sb_individualdevelopmentplanitemtemplate.json`, `sb_individualdevelopmentplan.json`, `sb_individualdevelopmentplanitem.json` (empty lists at start), `x_external_catalog.json`, `x_certification_requirements.json`. Each record has its primary key (`<table>id`) and an `x_slug`. Contact extensions: `x_targetjobprofileid` (lookup or null), `x_mentorcapacity` (int), `x_timezone` (str). `sb_skilllevel` rows have exactly one owner lookup: `sb_jobprofileid` (required level, `sb_requiredgradeid`), `sb_employeeid` (actual level, `sb_actualgradeid`), or `sb_learningcoursetemplateid` / `sb_learningpathtemplateid` (skill taught, `sb_requiredgradeid` = level reached). External catalog record: `x_externalcourseid`, `x_slug`, `title`, `provider`, `skill_slugs`, `level`, `duration_hours`, `cost_usd`, `url` (`https://example.com/...`).
- Development methods (slugs): `internal-course`, `learning-path`, `external-course`, `mentoring`, `certification`, `on-the-job-project`. IDP objectives: `promotion`, `role-change`, `onboarding`, `certification-renewal`.

- [ ] **Step 1: Write failing tests** in `test_data_integrity.py`:
  - `test_every_lookup_resolves`: walk all files; every dict that has `id` and `logicalname` points to an existing record in `<logicalname>.json`.
  - `test_scale_counts`: contacts ≥ 12, job profiles = 5, skills ≥ 25, path templates ≥ 5, course templates ≥ 20, module templates ≥ 60, external courses ≥ 40, certificate templates ≥ 10.
  - `test_demo_facts`: assert every row of the "Demo facts" table and the mentor and catalog lines (use `make_id` with the given slugs).
  - `test_cert_dates`: ≥ 3 certificates expire within 0–60 days of AS_OF_DATE, ≥ 1 is expired.
  - `test_every_contact_has_learning_history`: each contact has ≥ 1 `sb_learningcourse`.
  - `test_idp_template_per_job_profile`: each job profile has 1 IDP template with ≥ 2 item templates, at least 1 with `sb_isrequired = true`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement `build.py`. Content is authored in Python dicts, and the IDs come from slugs. Run `python -m growthpath.mockdata.build`.
- [ ] **Step 4:** Run tests → PASS.
- [ ] **Step 5:** Commit `feat(growthpath): mock HRM data following Dataverse contract`.

### Task 3: Tracing helpers

**Files:**
- Create: `growthpath/tracing.py`, `growthpath/tests/test_tracing.py`

**Interfaces:**
- Produces: `setup_tracing(enable_azure: bool = True) -> None` (pattern from `factory/challenge-2-monitor/monitor.py:41-55`, idempotent); `stage_span(name: str, **attrs) -> ContextManager[Span]` (span name `pdp.<name>`, attributes prefixed `growthpath.`); `current_trace_id() -> str | None` (hex)

- [ ] **Step 1:** Test `test_stage_span_records_attributes` with `InMemorySpanExporter` (`setup_tracing(enable_azure=False)` + test provider): span `pdp.compose` has attribute `growthpath.gap_count == 3`. Test `test_setup_tracing_idempotent` (calling twice does not raise).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat(growthpath): tracing helpers`.

### Task 4: Agent runtime, JSON contract, ID validator

**Files:**
- Create: `growthpath/runtime.py`, `growthpath/validation.py`, `growthpath/tests/test_runtime.py`, `growthpath/tests/test_validation.py`

**Interfaces:**
- Produces:
  - `ToolFn = Callable[..., str]`
  - `@dataclass AgentRun: agent: str; text: str; data: dict; tool_calls: list[dict]  # {"name","arguments","output"}; citations: list[dict]  # {"file_id","filename","quote"}; latency_ms: int; tokens: int  # sum of response.usage.total_tokens; json_retry: bool`. The orchestrator writes `latency_ms`, `tokens`, `json_retry`, the tool call count and the citation count as attributes of each stage span.
  - `extract_json(text: str) -> dict`: takes the last fenced json block, or the whole text. Raises `ValueError`.
  - `run_agent(openai_client, agent_name: str, input_text: str, tools: dict[str, ToolFn]) -> AgentRun`: Responses API with `extra_body={"agent_reference": {"name": agent_name, "type": "agent_reference"}}`, the function-call loop like `factory/challenge-1-build/agents.py:183-222`, and citations from `file_citation` annotations. If the JSON is bad, send once in the same conversation: "Return only valid JSON in one ```json block, same content." If it is still bad, raise `StageError(agent_name, reason)`.
  - `class StageError(Exception)` with `.stage`
  - `validation.known_ids() -> set[str]` (all primary keys in `data/*.json`, plus `x_externalcourseid`)
  - `validation.find_unknown_ids(obj) -> list[str]` (every GUID-pattern string in the nested obj that is not in `known_ids()`; the IDP draft's own new IDs are excluded by key `sb_individualdevelopmentplanid` / `sb_individualdevelopmentplanitemid`)
  - `validation.validate_idp_draft(draft: dict, contact_id: str) -> list[str]` (errors, empty = valid)

- [ ] **Step 1: Write failing tests** with a fake OpenAI client (in the test file: `responses.create` returns queued objects with `.output`, `.output_text`; `conversations.create/delete`):
  - `test_extract_json_fenced`, `test_extract_json_plain`, `test_extract_json_invalid_raises`
  - `test_run_agent_executes_tool_calls` (first response has a `function_call` for `echo` → second has the JSON text; `AgentRun.tool_calls[0]["name"] == "echo"`)
  - `test_run_agent_retries_once_then_raises` (2 invalid texts → `StageError` with `.stage == "x"`; exactly 2 `responses.create` text turns)
  - `test_find_unknown_ids` (a known contact ID passes; `str(uuid4())` is reported)
  - `test_validate_idp_draft_rules`: errors when `statuscode != 1`, when items are empty, when `sb_enddate - sb_startdate != 90 days`, when an item's `statuscode != 1`, when a required item template of the job profile's IDP template is missing (matched by `x_itemtemplateid` on the item), when `sb_contactid.id != contact_id`, and when the draft contains unknown IDs.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat(growthpath): agent runtime with json contract and id validator`.

### Task 5: Function tools over mock data

**Files:**
- Create: `growthpath/tools.py`, `growthpath/tests/test_tools.py`

**Interfaces:**
- Consumes: Task 2 data, `config`, `ids`
- Produces: `resolve_contact(ref: str) -> dict` (slug, GUID or full name; raises `LookupError` with valid slugs in the message), and these tools. Each tool returns a JSON `str`. Each tool returns `{"error": ...}` on bad input and does not raise.
  - `get_employee_profile(employee: str)`: contact, current and target job profile, actual skill levels `[{skill_id, skill, level}]`, learning history `[{template_id, kind: course|path|module, name, status, progress, completion_date, deadline, overdue}]`, mentor lookup
  - `get_skill_gaps(employee: str, target_job_profile_id: str | None = None)`: target defaults to `x_targetjobprofileid`, otherwise the current profile; returns `[{skill_id, skill, current_level, required_level, delta}]` with delta > 0, sorted by delta desc
  - `get_idp_template(job_profile_id: str)`: template + item templates
  - `find_internal_learning(employee: str, skill_ids: list[str])`: course and path templates that teach the skills (via `sb_skilllevel`), with `history_status` for this employee, `skills_covered`, and `duration`. Completed ones have `exclude: true`.
  - `search_external_catalog(skill_slugs: list[str], max_results: int = 5)`
  - `find_mentors(employee: str, skill_ids: list[str])`: contacts ≠ employee with actual level ≥ required level of the gap and `x_mentorcapacity > 0`, sorted by level desc then same timezone
  - `get_employee_certificates(employee: str)`: each with `status` valid | expiring | expired | perpetual, and `days_left`
  - `get_certification_requirements(job_profile_id: str)`
  - `TOOL_SCHEMAS: dict[str, dict]` (JSON-schema params for each tool), `TOOLS: dict[str, ToolFn]`

- [ ] **Step 1: Write failing tests** (using the Demo facts):
  - `test_resolve_contact_by_slug_name_guid`, `test_resolve_contact_unknown` (`LookupError`, the message contains `maya-chen`)
  - `test_gaps_maya` (`system-design` current 2, required 4, delta 2 present; ≥ 3 gaps)
  - `test_gaps_daniel_includes_etl_zero` (`etl-pipelines` current 0, required 3)
  - `test_internal_learning_excludes_completed` (`python-advanced` has `exclude: true` for Maya; `distributed-systems-fundamentals` progress 40)
  - `test_internal_learning_no_etl` (empty for `etl-pipelines`); `test_path_covers_two_gaps` (`data-engineering-path` `skills_covered` ⊇ sql, data-modeling)
  - `test_external_catalog_etl` (≥ 1 result)
  - `test_mentors_skip_zero_capacity` (`liam-park` is not in Maya's `system-design` mentors; ≥ 2 results)
  - `test_cert_status_sofia` (`cloud-security-associate` expiring with days_left 25; `kubernetes-operator` expired)
  - `test_tool_schemas_match_functions` (same keys in `TOOLS` and `TOOL_SCHEMAS`; the required params exist in the signatures)
  - `test_tools_return_error_json_for_unknown_employee`
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat(growthpath): function tools over mock dataverse data`.

### Task 6: Learning library and vector store

**Files:**
- Create: `growthpath/mockdata/library.py` (writes `growthpath/data/library/<course_template_id>.md`), `growthpath/data/library/*.md`, `growthpath/knowledge.py`, `growthpath/tests/test_library.py`

**Interfaces:**
- Consumes: `sb_learningcoursetemplate.json`, `sb_learningmoduletemplate.json`, `sb_skilllevel.json`
- Produces: one Markdown file per course template: front matter (`course_template_id`, `name`, `path`, `skills`, `duration`), a "Why take it" section, "Modules" (name, type, duration), and "Outcomes". 150–400 words of realistic internal-training text. `knowledge.ensure_vector_store(openai_client, rebuild: bool = False) -> str`: creates `contoso-learning-library`, uploads all `.md` with `vector_stores.file_batches.upload_and_poll`, saves the ID in `growthpath/.state.json`, and reuses it later.

- [ ] **Step 1:** Tests `test_one_doc_per_course_template`, `test_doc_front_matter_ids_match` (front-matter ID == file name == existing course template).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement the generator (the text is authored, not LLM-generated at runtime) and `knowledge.py`. **Step 4:** Run → PASS.
- [ ] **Step 5:** Live check: `python -m growthpath.knowledge`. It prints the vector store ID and file count == course templates. **If file search is unavailable in the project**, stop and report. The fallback (local keyword retrieval) is then a new task.
- [ ] **Step 6:** Commit `feat(growthpath): internal learning library and vector store`.

### Task 7: Agent definitions (all five)

**Files:**
- Create: `growthpath/agents.py`, `growthpath/prompts/*.md` (one per agent), `growthpath/tests/test_agents.py`

**Interfaces:**
- Consumes: `tools.TOOL_SCHEMAS`, `knowledge.ensure_vector_store`
- Produces: `@dataclass AgentSpec: name: str; prompt_file: str; tools: list[str]; file_search: bool`; `AGENT_SPECS: dict[str, AgentSpec]` (5 names from Global Constraints); `deploy_agents(only: list[str] | None = None) -> dict[str, str]` (name → version, via `client.agents.create_version` + `PromptAgentDefinition(model, instructions, tools=[FunctionTool(...)] + [FileSearchTool(vector_store_ids=[id])])`)
- Tool assignment: gap-analyst `get_employee_profile`, `get_skill_gaps`, `get_idp_template`; curator `find_internal_learning`, `search_external_catalog` + file search; mentor `find_mentors`; guardian `get_employee_certificates`, `get_certification_requirements`; composer none.
- Each prompt ends with the exact output JSON contract from spec §5.4 and the rule "Use only IDs returned by tools or given in the input. Never invent IDs." The curator prompt holds the curator rules from spec §5.5. The composer prompt holds the IDP output shape from spec §5.5: `sb_individualdevelopmentplan` with `statuscode` 1, `sb_startdate` = AS_OF_DATE, `sb_enddate` = +90 days; items with `sb_developmentmethodid` lookup, `statuscode` 1, and `x_itemtemplateid` for template-based items; references in `sb_description`. It also holds the 10% time-budget rule and the Markdown summary after the JSON block. The composer also has an "update" mode: the input contains `MODE: UPDATE` and `EXISTING_IDP`. In that mode it keeps the existing items and adds or updates only the certification-renewal items.

- [ ] **Step 1:** Tests `test_specs_reference_known_tools` (every tool in specs ∈ `TOOL_SCHEMAS`), `test_prompts_exist_and_contain_contract` (each prompt file contains `"Never invent IDs"` and a ```json example).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Live: `python -m growthpath.agents` deploys all 5 and prints the versions.
- [ ] **Step 6:** Commit `feat(growthpath): five foundry agents with tools and prompts`.

### Task 8: Orchestrator (PoC finish line)

**Files:**
- Create: `growthpath/orchestrator.py`, `growthpath/tests/test_orchestrator.py`

**Interfaces:**
- Consumes: `runtime.run_agent`, `AgentRun`, `StageError`, `tools.TOOLS`, `tools.resolve_contact`, `validation.validate_idp_draft`, `tracing.stage_span`
- Produces:
  - `@dataclass PdpRun: contact_id: str; target_job_profile_id: str | None; stages: dict[str, AgentRun | None]; errors: dict[str, str]; idp: dict | None; markdown: str; validation_errors: list[str]; trace_id: str | None; created_at: str`
  - `generate_pdp(employee: str, target_job_profile_id: str | None = None, *, runner=run_agent, parallel: bool = True, openai_client=None) -> PdpRun`
  - CLI: `python -m growthpath.orchestrator --employee maya-chen [--target <slug>] [--sequential]` prints the Markdown PDP, validation result and trace ID.
- Flow: span `pdp.generate` → gap (`pdp.gap_analysis`) → if gaps: curator, mentor, guardian in a `ThreadPoolExecutor(max_workers=3)` when `parallel`, otherwise in order; if no gaps: only the guardian → composer input = JSON of all stage outputs + IDP template → validate. A failed specialist stage goes into `errors`, and the composer still runs with what exists. A failed gap or composer stage → `idp = None`. The Composer must not add a template item twice.

- [ ] **Step 1: Write failing tests** with a fake `runner(openai_client, agent_name, input_text, tools)` that returns canned `AgentRun`s:
  - `test_generate_calls_stages_in_order_sequential` (the call order is gap, curator, mentor, guardian, composer)
  - `test_generate_skips_specialists_when_no_gaps` (gap data `gaps: []` → only gap, guardian, composer called)
  - `test_specialist_failure_is_recorded_and_composer_runs` (mentor raises `StageError` → `errors["mentor-matcher"]` set; composer called)
  - `test_validation_errors_attached` (composer returns a draft with an unknown ID → `validation_errors` not empty)
  - `test_unknown_employee_raises_before_any_agent` (`LookupError`, runner not called)
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5: PoC smoke (live):** `python -m growthpath.orchestrator --employee maya-chen --sequential`. Expected: the Markdown PDP mentions system design, cites at least one internal course file, and validation is `OK`. The trace is visible in Foundry → Tracing.
- [ ] **Step 6:** Commit `feat(growthpath): pdp orchestrator with fan-out and validation`.

**— PoC done. Week work follows. —**

### Task 9: Run persistence and replay

**Files:**
- Create: `growthpath/store.py`, `growthpath/tests/test_store.py`. Modify: `growthpath/orchestrator.py` (save after each live run; flag `--replay`)

**Interfaces:**
- Produces: `save_run(run: PdpRun) -> Path` (`output/runs/<contact_id>.json`, plus `output/pdp/<contact_id>.json` and `.md` when `idp` exists); `load_run(contact_id: str) -> PdpRun` (raises `FileNotFoundError` with "run live first: python -m growthpath.orchestrator --employee <slug>"); `load_idp(contact_id: str) -> dict | None`
- [ ] **Step 1:** Tests `test_save_load_roundtrip`, `test_replay_missing_run` (message contains "run live first"). **Step 2:** FAIL. **Step 3:** Implement and wire into the orchestrator CLI. **Step 4:** PASS. **Step 5:** Commit `feat(growthpath): run persistence and replay mode`.

### Task 10: Certificate watch (proactive flow)

**Files:**
- Create: `growthpath/cert_watch.py`, `growthpath/tests/test_cert_watch.py`

**Interfaces:**
- Consumes: `tools.get_employee_certificates`, `store.load_idp`, `store.save_run`, `generate_pdp`, `run_agent`
- Produces: `scan(as_of: date = AS_OF_DATE) -> list[dict]` (`{contact_id, slug, cert_id, status, days_left}` for expiring or expired); `watch(runner=run_agent) -> list[PdpRun]`: for each affected employee, if there is no saved IDP, call `generate_pdp`; otherwise run guardian → curator (for the renewal skills) → composer with `MODE: UPDATE` + `EXISTING_IDP`, then validate and save. Span `pdp.cert_watch`. CLI `python -m growthpath.cert_watch`.
- [ ] **Step 1:** Tests `test_scan_finds_sofia_both_certs`, `test_watch_updates_existing_idp_keeps_items` (fake runner; existing items still present; composer input contains `MODE: UPDATE`), `test_watch_generates_when_no_idp`. **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS. **Step 5:** Commit `feat(growthpath): proactive certificate watch`.

### Task 11: Portal workflow mirror

**Files:**
- Create: `growthpath/workflow_portal.py`

**Interfaces:**
- Produces: `create_workflow(name: str = "growthpath-idp-workflow") -> str`, the same YAML structure as `factory/challenge-4-deploy/deploy.py:267-340` with 5 `InvokeAzureAgent` steps in the order gap → curator → mentor → guardian → composer, then `EndConversation`.
- [ ] **Step 1:** Live: `python -m growthpath.workflow_portal`. It prints the agent name and version. Open the Foundry portal: the workflow shows 5 nodes. Take screenshots into `submission/images/`.
- [ ] **Step 2:** Try one run from the portal with "Build an IDP for maya-chen". If a function tool call blocks it, record the limit in `submission/notes.md`. Do not spend more than about 1 hour on this.
- [ ] **Step 3:** Commit `feat(growthpath): foundry portal workflow mirror`.

### Task 12: Evaluation dataset and custom evaluators

**Files:**
- Create: `growthpath/evaluation/dataset.jsonl`, `growthpath/evaluation/custom_evaluators.py`, `growthpath/evaluation/run_eval.py`, `growthpath/tests/test_custom_evaluators.py`

**Interfaces:**
- Dataset row: `{"case_id", "employee", "target_job_profile": slug|null, "expected_gap_skills": [slugs], "expected_cert_actions": {cert_slug: "renew"|"obtain"}, "must_not_recommend": [template slugs], "notes"}`. 20 rows: the 3 personas, every other contact, plus edge cases: no gaps, a skill with no internal course, no mentor with capacity, expired cert, unknown employee (expect error).
- Custom evaluators (callables `__call__(*, run: dict, case: dict) -> dict`): `NoInventedIdsEvaluator` → `{"no_invented_ids": 1|0, "unknown_ids": [...]}`; `GapCoverageEvaluator` → share of expected gap skills with ≥ 1 IDP item; `CertCoverageEvaluator` → share of expected cert actions present; `TimeBudgetEvaluator` → 1 if total hours ≤ budget × 13 weeks; `NoCompletedRecommendedEvaluator`.
- `run_eval.py`: `--replay` uses saved runs, otherwise runs live. Built-in evaluators via `azure.ai.evaluation`: `GroundednessEvaluator` (curator output vs file-search quotes), `RelevanceEvaluator`, `CoherenceEvaluator`, `TaskAdherenceEvaluator`, `ToolCallAccuracyEvaluator` (gap analyst and curator tool calls). The judge model = `MODEL_DEPLOYMENT_NAME`. It writes `output/eval/results.json` and `output/eval/summary.md` (mean per metric, failed cases) and sends the results to the Foundry project (`azure_ai_project`) so they show in the portal.
- [ ] **Step 1:** Unit tests for each custom evaluator on hand-made `run` dicts (one pass and one fail case each). **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS.
- [ ] **Step 5:** Live: `python -m growthpath.evaluation.run_eval`. Expected: summary written, `no_invented_ids` mean = 1.0, other metrics reported. Record the numbers for the document.
- [ ] **Step 6:** Commit `feat(growthpath): evaluation dataset and evaluators`.

### Task 13: Streamlit UI

**Files:**
- Create: `growthpath/app.py`

**Interfaces:**
- Consumes: `tools.resolve_contact`, `generate_pdp`, `store.load_run`, `cert_watch.scan`, `cert_watch.watch`
- Layout: sidebar (employee select by name, optional target job profile, Live / Replay toggle, button "Generate IDP"); main: status line (validation OK or the error list, trace ID); tabs "Plan" (Markdown), "Dataverse draft" (IDP JSON), "Agents" (one expander per stage: output JSON, tool calls, citations, latency), "Certificate watch" (scan table + button "Run watch").
- [ ] **Step 1:** Run `streamlit run growthpath/app.py`. Replay for all 3 personas renders without exceptions. An unknown employee is not possible in the select. A stage error shows in the "Agents" tab while the other tabs render.
- [ ] **Step 2:** Commit `feat(growthpath): streamlit demo ui`.

### Task 14: README and CI evaluation gate

**Files:**
- Create: `growthpath/README.md`, `.github/workflows/growthpath-eval.yml`

- [ ] **Step 1:** README: what it is, the architecture diagram (mermaid from spec §5.2), setup (`.env`, `knowledge`, `agents`), demo commands, tests, eval. A note that the data is synthetic and follows a real Dataverse contract.
- [ ] **Step 2:** The workflow runs on PRs touching `growthpath/**`: unit tests, and `run_eval --replay` with only the custom evaluators. It fails if `no_invented_ids` < 1.0 or `gap_coverage` < 0.8. Pin the actions to SHAs the same way as the existing `.github/workflows/deploy-pages.yml`.
- [ ] **Step 3:** Commit `docs(growthpath): readme and eval ci gate`.

### Task 15: Submission package

**Files:**
- Create: `submission/GrowthPath-solution.md`, `submission/GrowthPath-solution.docx` (+ PDF export), `submission/video-script.md`, `submission/images/*`

- [ ] **Step 1:** The document sections follow the activity's steps. Step 1: problem, users (employee, manager, L&D specialist), agents, tools and data, why multi-agent. Step 2: observability, evaluation, governance. Step 3: workflow sequence, data passed, tool and retrieval steps, final output, deploy / monitor / evaluate / improve. Also: Dataverse mapping and proposed extensions, Impact (measured + estimates clearly labelled), limits.
- [ ] **Step 2:** Diagrams: the architecture and the sequence diagram rendered to PNG. Screenshots: traces, the portal workflow, eval results, the UI.
- [ ] **Step 3:** Ask the author whether the `sb_*` names may be shown or must be aliased (spec §8). Apply the answer.
- [ ] **Step 4:** Video script, 5–7 minutes: problem → live demo (Maya, Daniel, Sofia's cert watch) → traces → evals → what the course concepts changed.
- [ ] **Step 5:** Export the `.docx` and PDF. Commit `docs(growthpath): submission package`.
