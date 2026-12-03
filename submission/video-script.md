# GrowthPath: video script (6 to 7 minutes)

Language: English. Speak slowly. Short sentences. All data is fictional (Contoso).

Before you record:
- Streamlit UI open. Foundry portal open on Traces and on the evaluation run.
- Replay mode ready as a fallback for every live step.
- Do not show the `.env` file, endpoints or subscription IDs.

## 0:00 to 0:40. The problem

**Show:** Title slide "GrowthPath". Then a slide with three bullets: slow plans, weak plans, lapsed certificates.

**Say:**
- "Hello. I am presenting GrowthPath."
- "I work on an HR product. It has a learning module."
- "Development plans are manual. A manager compares skills, searches courses, finds a mentor and checks certificates."
- "It takes hours. And certificates expire without a warning."
- "GrowthPath is a team of five agents that builds and updates this plan."

## 0:40 to 1:30. The design

**Show:** Architecture diagram from the document (flowchart).

**Say:**
- "There are five agents. Each has one job."
- "The gap analyst finds the skill gaps."
- "Then three agents run in parallel. The curator picks courses. The mentor matcher picks mentors. The certification guardian checks certificates."
- "The composer merges all results into a 90-day plan."
- "The composer has no tools. It cannot invent items."
- "After the composer, code checks the plan. Code owns dates, IDs and status codes."
- "The plan is a draft. The manager approves it."
- "Agents 1 to 4 use gpt-4.1-mini. The composer uses gpt-oss-120b. I used it because of the trial quota, and o4-mini is deprecated."

## 1:30 to 2:50. Demo 1: Maya, promotion

**Show:** Streamlit UI. Pick Maya Chen. Target: Senior Backend Engineer. Mode Live. Press "Generate IDP". Then the Plan tab.

**Say:**
- "Maya is a backend engineer. She wants to become senior."
- "I press Generate. The agents work now. This takes about one minute."
- (While waiting) "The three middle agents run at the same time."
- "Here is the plan. It has milestones for 90 days."
- "Each internal course has a source. The source is a file in the learning library."
- "There is a mentor. Liam Park is the best match on paper, but he has no free capacity. So the system does not pick him."
- "The plan is 48 hours. The budget is 52 hours. Code enforces this."
- "Validation says OK. Every ID exists in the data."

**Show:** Agents tab. Point to tool calls, citations, latency.

**Say:** "Here I see what each agent did. I see tool calls, citations and time."

## 2:50 to 3:35. Demo 2: Daniel, role change

**Show:** Pick Daniel Okafor. Target: Data Engineer. Use Replay if time is short. Plan tab.

**Say:**
- "Daniel is a QA engineer. He moves to data engineering."
- "One skill has no internal course. It is ETL pipelines."
- "The curator uses the external catalog for this gap. It says so in the plan."
- "Daniel already completed some testing courses. The plan does not repeat them."
- "The plan is 46 hours."

## 3:35 to 4:25. Demo 3: Sofia, certificate watch

**Show:** UI tab "Certificate watch". Show the scan table. Press "Run watch" (Live) or show the saved result.

**Say:**
- "Now the proactive flow. Nobody asks for a plan."
- "The watch scans all employees. As-of date is 3 December 2026."
- "Sofia has two certificates with a problem."
- "Cloud Security Associate expires on 28 December."
- "Kubernetes Operator expired in October."
- "The watch runs the guardian, the curator and the composer in update mode."
- "The composer keeps every old item. It adds only the renewal steps."
- "If the composer drops an old item, code puts it back."
- "Sofia's plan now has renewal steps, and it is 24 hours."

## 4:25 to 5:15. Traces

**Show:** Foundry portal, trace for the Maya run. Open `pdp.generate`. Show five child spans and the overlap of three agents. Click one span to show attributes.

**Say:**
- "Every run is one trace in Application Insights."
- "The parent span is pdp.generate. Each agent has a child span."
- "You can see the fan-out. Three agents overlap in time."
- "Each span has latency, tokens, tool call count and JSON retry."
- "In my runs the composer is the slowest stage. The curator uses the most tokens."
- "The guardrail adds how many items it dropped."
- "With this, I know which agent is slow, which tool fails, and where a bad ID comes from."

## 5:15 to 6:15. Evaluation, before and after

**Show:** Table "before and after" from the document. Then the Foundry evaluation view.

**Say:**
- "I built a dataset of 20 cases. It has personas and edge cases."
- "I use code evaluators and Foundry evaluators."
- "Code evaluators check IDs, gap coverage, certificate coverage, time budget and completed courses."
- "Foundry evaluators check groundedness, relevance, coherence, task adherence and tool call accuracy."
- "The first run found two problems. Sofia's plan had 88 hours against a 52-hour budget. And a completed course came back."
- "I fixed this in code, not only in the prompt."
- "After the fix, 19 of 20 plans fit the budget. Groundedness and relevance are 5."
- "Tool call accuracy went from 2.75 to 5. The traces showed a duplicate tool call in the gap analyst. I removed it."
- "There is a cost. Gap coverage on high-priority gaps is 0.94 over all 20 cases. The hour cap drops low-priority gaps."
- "I am honest about this. LLM judge scores vary between runs."

## 6:15 to 7:00. Reflection

**Show:** Slide with three lines: "Models propose. Code decides." "Measure, then fix." "Human approves."

**Say:**
- "The course moved this idea from prototype to production-ready in three ways."
- "First, specialised agents. Small agents are easy to test and to trace."
- "Second, grounding. Internal material has citations. Everything else comes from tools."
- "Third, evaluation and governance. I measured, I found real problems, and I moved fixed rules from prompts into code."
- "The Foundry portal workflow shows the design. But local tools cannot run in a server-side workflow. So the real run is in my Python orchestrator. Next step: move the tools to MCP or Azure Functions."
- "Impact numbers in my document are measured, or clearly marked as assumptions."
- "Thank you."
