# GrowthPath: video script (5 to 6 minutes)

Language: English. Speak slowly. Short sentences. All data is fictional (Contoso).

## Before you record

- Start the UI: `.venv/Scripts/python -m streamlit run growthpath/app.py`
- Replay fallback in the CLI: `.venv/Scripts/python -m growthpath.orchestrator --employee maya-chen --replay`
- Reproduce the evaluation: `.venv/Scripts/python -m growthpath.evaluation.run_eval --replay`
- Run Maya live once beforehand. Traces need a few minutes to appear in Foundry. Open that trace in a tab.
- Open the Foundry evaluation run in another tab.
- Use Live for Maya, then cut the waiting time when you edit. Use Replay for Daniel and say so. Run watch works only in Live mode. Without Live, show the saved Sofia plan in Replay.
- Do not show the `.env` file, endpoints or subscription IDs.

## 0:00 to 0:35. The problem

**Show:** Title slide. Then three bullets: slow plans, weak plans, lapsed certificates.

**Say:**
- "Hello. This is GrowthPath."
- "I work with an HRM system that has a learning module."
- "Development plans are manual. A manager compares skills, searches courses, finds a mentor and checks certificates."
- "It takes hours. And certificates expire without a warning."
- "GrowthPath is a team of five agents that builds and updates this plan."

## 0:35 to 1:25. The design and the decisions

**Show:** Architecture diagram from the document.

**Say:**
- "The gap analyst finds skill gaps. Then three agents run in parallel: the curator, the mentor matcher and the certification guardian. The composer writes the plan."
- "The composer has no tools. It cannot invent items. Code then fixes dates and IDs and checks every ID."
- "Decision one: a Python orchestrator, not an orchestrator agent. It is deterministic, easy to trace and easy to test."
- "Decision two: agents 1 to 4 use gpt-4.1-mini. The composer uses gpt-oss-120b. The trial quota is limited and o4-mini is deprecated."
- "The plan is a draft. A manager approves it."

## 1:25 to 2:35. Demo 1: Maya, promotion

**Show:** Streamlit UI. Maya Chen, target Senior Backend Engineer, Live. Press "Generate IDP". Then the Plan tab, then the Agents tab.

**Say:**
- "Maya is a backend engineer. She wants to become senior."
- "I press Generate. The three middle agents run at the same time."
- "Here is the plan. It has milestones for 90 days."
- "The internal course has a source: a file in the learning library."
- "The mentor is Omar Haddad. He has a higher skill level and free capacity."
- "The plan is 46 hours. The budget is 52 hours. Code enforces this."
- "Validation says OK. Every ID exists in the data."
- (Agents tab) "Here I see tool calls, citations and time for each agent."

## 2:35 to 3:05. Demo 2: Daniel, role change

**Show:** Daniel Okafor, target Data Engineer, Replay. Plan tab.

**Say:**
- "Daniel is a QA engineer. He moves to data engineering. This is a saved run."
- "Some skills have no internal course. The curator uses the external catalog and says so."
- "Daniel already completed some courses. The plan does not repeat them."

## 3:05 to 3:50. Demo 3: Sofia, certificate watch

**Show:** Tab "Certificate watch". Scan table. Press "Run watch" in Live, or show the saved Sofia plan in Replay.

**Say:**
- "Now the proactive flow. Nobody asks for a plan."
- "The watch scans all employees. The as-of date is 3 December 2026."
- "Sofia's Cloud Security certificate expires on 28 December. Her Kubernetes certificate expired in October."
- "The composer runs in update mode. It keeps every old item and adds only renewal steps."
- "If the composer drops an old item, code puts it back."

## 3:50 to 4:30. Traces

**Show:** Foundry trace of the Maya run. `pdp.generate`, five child spans, the overlap. Click one span to show attributes.

**Say:**
- "Every run is one trace. The parent span is pdp.generate. Each agent has a child span."
- "Three agents overlap in time. That is the fan-out."
- "Each span has latency, tokens, tool calls and JSON retry. The guardrail adds how many items it dropped."
- "With this I see which agent is slow, which tool fails and where a bad ID comes from."

## 4:30 to 5:20. Evaluation

**Show:** The before and after table. Then the Foundry evaluation view.

**Say:**
- "I built a dataset of 20 cases, with personas and edge cases. I use code evaluators and Foundry evaluators."
- "On 5 cases, before and after the guardrails: Sofia's plan fell from 88 hours to 24. A repeated course disappeared. Tool call accuracy rose from 2.75 to 5."
- "Then I ran all 20 cases. No invented IDs. Every certificate has an action. High-priority gap coverage is 0.94."
- "19 of 20 plans fit the budget. The miss was Grace, with 92 hours. I found the cause. The guard kept long paths to cover high-priority gaps. I fixed it. The re-run was 36 hours."
- "A pull request gate runs the checks in CI. Judge scores vary between runs, so I treat them as signals."

## 5:20 to 6:00. Reflection

**Show:** Slide: "Models propose. Code decides." "Measure, then fix." "Human approves."

**Say:**
- "Three course ideas moved this from prototype to production-ready."
- "First, specialised agents. Small agents are easy to test and to trace."
- "Second, grounding. Internal material has citations. Everything else comes from tools."
- "Third, evaluation and governance. I measured, I found real problems, and I moved fixed rules from prompts into code."
- "The portal workflow shows the design. Local tools cannot run server-side, so the real run is my orchestrator. Next step: move the tools to MCP or Azure Functions."
- "Impact numbers in my document are measured, or marked as assumptions. Thank you."
